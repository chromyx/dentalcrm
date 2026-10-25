import mimetypes

from django.contrib import messages
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET, require_POST

from apps.core.models import ClinicSettings
from apps.people.models import Person

from .forms import ExpenseForm
from .models import Expense


def overview(request):
    """Finances for the whole clinic: totals for the period, and every patient's costs (payments join in C1)."""
    from . import services

    period = request.GET.get("period", "month")
    period = period if period in dict(services.PERIODS) else "month"
    return render(request, "finance/overview.html", {**services.clinic_overview(period), "period": period,
                                                     "periods": services.PERIODS, "nav_active": "finance"})


def _expenses_tab(person_pk):
    return f"{reverse('people:detail', args=[person_pk])}?tab=money"


def _page(request, person, expense):
    form = ExpenseForm(request.POST or None, request.FILES or None, instance=expense, person=person)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, _("Expense saved."))
        return redirect(_expenses_tab(person.pk))
    return render(request, "finance/expense_form.html", {
        "form": form, "person": person, "expense": expense, "nav_active": "patients" if person.is_patient else "leads",
    })


def create(request, person_pk):
    person = get_object_or_404(Person, pk=person_pk)
    expense = Expense(person=person, is_sample=person.is_sample, currency=ClinicSettings.get().default_currency,
                      category=request.GET.get("category") if request.GET.get("category") in Expense.Category.values else "")
    return _page(request, person, expense)


def edit(request, pk):
    expense = get_object_or_404(Expense.all_objects.select_related("person"), pk=pk)
    return _page(request, expense.person, expense)


@require_POST
def archive(request, pk):
    expense = get_object_or_404(Expense.all_objects, pk=pk)
    if request.POST.get("restore"):
        expense.restore()
        messages.success(request, _("Restored."))
    else:
        expense.archive()
        messages.success(request, _("Expense archived. Nothing was deleted; it can be restored."))
    return redirect(_expenses_tab(expense.person_id))


@require_GET
def receipt(request, pk):
    expense = get_object_or_404(Expense.all_objects, pk=pk)
    if not expense.receipt:
        raise Http404
    content_type = mimetypes.guess_type(expense.receipt.name)[0] or "application/octet-stream"
    response = FileResponse(expense.receipt.open("rb"), content_type=content_type)
    response["Cache-Control"] = "private, no-store"
    return response
