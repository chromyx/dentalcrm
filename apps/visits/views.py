from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET, require_POST

from apps.catalogue.models import Service
from apps.core.models import ClinicSettings
from apps.people.models import Person
from apps.quotations.forms import errors_text
from apps.quotations.models import QuotationVersion

from . import pdf, services
from .forms import ItemFormSet, VisitForm, item_initial, row_data
from .models import Visit


def _visits_tab(person_pk):
    return f"{reverse('people:detail', args=[person_pk])}?tab=visits"


def _services_for(visit):
    used = visit.items.exclude(service=None).values_list("service_id", flat=True) if visit.pk else []
    return Service.objects.filter(Q(active=True) | Q(pk__in=used)).select_related("category")


def _page(request, person, visit):
    """One page for the whole visit: date, status and treatments, saved with one button."""
    services_qs = _services_for(visit)
    form = VisitForm(request.POST or None, instance=visit, prefix="v")
    items = ItemFormSet(request.POST or None, prefix="items", initial=item_initial(visit), form_kwargs={"services_qs": services_qs})
    if request.method == "POST":
        if form.is_valid() and items.is_valid():
            try:
                with transaction.atomic():
                    services.save_visit(form.save(commit=False), row_data(items))
            except ValidationError as exc:
                messages.error(request, errors_text(exc))
            else:
                messages.success(request, _("Visit saved."))
                return redirect(_visits_tab(person.pk))
        else:
            messages.error(request, _("Please check the highlighted fields. Nothing was saved."))
    return render(request, "visits/visit_form.html", {
        "person": person, "visit": visit, "form": form, "items": items,
        "price_data": services.price_data(person, form["currency"].value() or visit.currency, services_qs),
        "nav_active": "patients" if person.is_patient else "leads",
    })


def create(request, person_pk):
    person = get_object_or_404(Person, pk=person_pk)
    visit = Visit(person=person, number=services.next_number(person), currency=ClinicSettings.get().default_currency,
                  is_sample=person.is_sample)
    return _page(request, person, visit)


def edit(request, pk):
    visit = get_object_or_404(Visit.all_objects.select_related("person"), pk=pk)
    return _page(request, visit.person, visit)


@require_POST
def done(request, pk):
    visit = get_object_or_404(Visit, pk=pk)
    services.mark_done(visit)
    messages.success(request, _("%(visit)s marked as done.") % {"visit": visit.label})
    return redirect(_visits_tab(visit.person_id))


@require_POST
def archive(request, pk):
    visit = get_object_or_404(Visit.all_objects, pk=pk)
    if request.POST.get("restore"):
        visit.restore()
        messages.success(request, _("Restored."))
    else:
        visit.archive()
        messages.success(request, _("Visit archived. Nothing was deleted; it can be restored."))
    return redirect(_visits_tab(visit.person_id))


@require_POST
def plan(request, version_pk):
    version = get_object_or_404(QuotationVersion.objects.select_related("quotation__person"), pk=version_pk)
    try:
        created = services.plan_from_quotation(version)
    except ValidationError as exc:
        messages.error(request, errors_text(exc))
        return redirect("quotations:version", pk=version.pk)
    messages.success(request, _("Visits planned: %(list)s.") % {"list": ", ".join(str(v.label) for v in created)})
    return redirect(_visits_tab(version.quotation.person_id))


@require_GET
def visit_pdf(request, pk):
    """Made fresh from the visit each time: a treatment summary once done, the planned treatments before that."""
    visit = get_object_or_404(Visit.all_objects.select_related("person"), pk=pk)
    language = request.GET.get("lang") if request.GET.get("lang") in ("it", "en") else None
    disposition = "attachment" if request.GET.get("download") else "inline"
    response = HttpResponse(pdf.render_pdf(visit, language), content_type="application/pdf")
    response["Content-Disposition"] = f'{disposition}; filename="{pdf.filename(visit)}"'
    response["Cache-Control"] = "private, no-store"
    return response
