from datetime import date

from django.contrib import messages
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET, require_POST

from apps.core.http import next_url, open_stored, served_type
from apps.core.models import ClinicSettings
from apps.people.models import Person

from . import pdf, services
from .forms import ExpenseForm, PaymentForm
from .models import Expense, Payment
from apps.people.access import admin_only, check, person_for


def _date(text):
    try:
        return date.fromisoformat(text)
    except (TypeError, ValueError):
        return None


def _period(request):
    """(period, start, end) from ?period= or ?from=&to=."""
    period = request.GET.get("period", "month")
    start, end = _date(request.GET.get("from")), _date(request.GET.get("to"))
    if start and end:
        period = "custom"
    elif period not in dict(services.PERIODS):
        period = "month"
    return period, start, end


@admin_only
def overview(request):
    """Finances for the whole clinic: key figures, 12 months, breakdowns, every patient, who still owes."""
    period, start, end = _period(request)
    if request.GET.get("export") == "csv" and request.user.is_superuser:  # downloads are the Owner's
        first, last = services.period_range(period, start=start, end=end)
        response = HttpResponse(services.export_csv(first, last), content_type="text/csv; charset=utf-8")
        name = f"finances-{first or 'all'}-{last or 'time'}.csv"
        response["Content-Disposition"] = f'attachment; filename="{name}"'
        return response
    data = services.clinic_overview(period, start=start, end=end)
    from apps.marketing import services as marketing

    first, last = data["start"], data["end"]
    data["campaign_groups"] = marketing.campaign_groups(first, last)
    spend = sum((g["spend"] for g in data["campaign_groups"]), 0)
    past = sum((g["past"] for g in data["campaign_groups"]), 0)
    data["ads"] = {"spend": spend, "past": past, "all": spend + past,
                   "leads": sum(g["leads"] for g in data["campaign_groups"]),
                   "patients": sum(g["patients"] for g in data["campaign_groups"]),
                   "received": sum((g["received"] for g in data["campaign_groups"]), 0)}
    data["breakdowns"] = [  # three cards of the same shape: where money came from, how it came, where it went
        (_("Where patients came from"), data["by_source"], _("No payments in this period."), "in"),
        (_("How patients paid"), data["by_method"], _("No payments in this period."), "in"),
        (_("Where the money went"), data["cost_groups"], _("No costs in this period."), "out"),
    ]
    return render(request, "finance/overview.html", {**data, "period": period, "periods": services.PERIODS,
                                                     "query": request.GET.urlencode(), "nav_active": "finance"})


@admin_only
def received(request):
    """Received → every payment behind the figure: who paid, how, and when it was entered in the CRM."""
    from django.contrib.contenttypes.models import ContentType

    from apps.audit.models import AuditLog

    period, start, end = _period(request)
    first, last = services.period_range(period, start=start, end=end)
    payments = list(services.paid_in(first, last))
    entered = dict(AuditLog.objects.filter(content_type=ContentType.objects.get_for_model(Payment), action=AuditLog.Action.CREATE,
                                           object_id__in=[str(p.pk) for p in payments]).values_list("object_id", "at"))
    for p in payments:
        p.entered = entered.get(str(p.pk))
    return render(request, "finance/received.html", {
        "payments": payments, "total": sum((p.signed_eur for p in payments), services.ZERO), "start": first, "end": last,
        "period": period, "periods": services.PERIODS, "query": request.GET.urlencode(), "nav_active": "finance"})


def _payment_page(request, person, payment):
    form = PaymentForm(request.POST or None, instance=payment, person=person)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, _("Payment saved."))
        return redirect(_expenses_tab(person.pk))
    return render(request, "finance/payment_form.html", {
        "form": form, "person": person, "payment": payment, "money": services.money(person),
        "nav_active": "patients" if person.is_patient else "leads",
    })


def payment_create(request, person_pk):
    person = person_for(request, person_pk)
    payment = Payment(person=person, is_sample=person.is_sample, currency=ClinicSettings.get().default_currency)
    if (visit := request.GET.get("visit", "")).isdigit():
        payment.visit = person.visits.filter(pk=int(visit)).first()
    return _payment_page(request, person, payment)


def payment_edit(request, pk):
    payment = get_object_or_404(Payment.all_objects.select_related("person"), pk=pk)
    return _payment_page(request, check(request, payment.person), payment)


@require_POST
def payment_archive(request, pk):
    payment = get_object_or_404(Payment.all_objects.select_related("person"), pk=pk)
    check(request, payment.person)
    if request.POST.get("restore"):
        payment.restore()
        messages.success(request, _("Restored."))
    else:
        payment.archive()
        messages.success(request, _("Payment archived. Nothing was deleted; it can be restored."))
    return redirect(_expenses_tab(payment.person_id))


@require_POST
def payment_mark_paid(request, pk):
    """An amount that was to be paid at the visit has now been paid: one tap, dated today."""
    from django.utils import timezone

    payment = get_object_or_404(Payment.objects.select_related("person"), pk=pk)
    check(request, payment.person)
    if payment.status == Payment.Status.EXPECTED:
        payment.status, payment.date = Payment.Status.PAID, timezone.localdate()
        if request.POST.get("method") in Payment.Method.values:
            payment.method = request.POST["method"]
        payment.save()
        messages.success(request, _("Marked as paid."))
    return redirect(next_url(request, _expenses_tab(payment.person_id)))


@require_GET
def payment_receipt(request, pk):
    """A payment receipt PDF in the patient's language, made from the payment each time."""
    payment = get_object_or_404(Payment.all_objects.select_related("person", "visit"), pk=pk)
    check(request, payment.person)
    response = HttpResponse(pdf.receipt_pdf(payment), content_type="application/pdf")
    disposition = "attachment" if request.GET.get("download") else "inline"
    response["Content-Disposition"] = f'{disposition}; filename="{pdf.receipt_filename(payment)}"'
    response["Cache-Control"] = "private, no-store"
    return response


def _expenses_tab(person_pk):
    return f"{reverse('people:detail', args=[person_pk])}?tab=money"


def _page(request, person, expense):
    form = ExpenseForm(request.POST or None, request.FILES or None, instance=expense, person=person)
    if request.method == "POST" and form.is_valid():
        from apps.visits.services import travel_saved

        travel_saved(form.save())
        messages.success(request, _("Expense saved."))
        return redirect(_expenses_tab(person.pk))
    return render(request, "finance/expense_form.html", {
        "form": form, "person": person, "expense": expense, "nav_active": "patients" if person.is_patient else "leads",
    })


def create(request, person_pk):
    person = person_for(request, person_pk)
    expense = Expense(person=person, is_sample=person.is_sample, currency=ClinicSettings.get().default_currency,
                      category=request.GET.get("category") if request.GET.get("category") in Expense.Category.values else "")
    return _page(request, person, expense)


def edit(request, pk):
    expense = get_object_or_404(Expense.all_objects.select_related("person"), pk=pk)
    return _page(request, check(request, expense.person), expense)


@require_POST
def archive(request, pk):
    expense = get_object_or_404(Expense.all_objects.select_related("person"), pk=pk)
    check(request, expense.person)
    if request.POST.get("restore"):
        expense.restore()
        messages.success(request, _("Restored."))
    else:
        expense.archive()
        messages.success(request, _("Expense archived. Nothing was deleted; it can be restored."))
    return redirect(_expenses_tab(expense.person_id))


@require_GET
def receipt(request, pk):
    expense = get_object_or_404(Expense.all_objects.select_related("person"), pk=pk)
    check(request, expense.person)
    if not expense.receipt:
        raise Http404
    content_type = served_type(expense.receipt.name)
    response = FileResponse(open_stored(expense.receipt), content_type=content_type,
                            as_attachment=content_type == "application/octet-stream")
    response["Cache-Control"] = "private, no-store"
    return response
