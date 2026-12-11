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
from apps.core import live
from apps.core.http import next_url
from apps.core.models import ClinicSettings
from apps.people.models import Person
from apps.quotations.forms import errors_text
from apps.quotations.models import QuotationVersion

from . import pdf, services
from .forms import AppointmentForm, ItemFormSet, VisitForm, item_initial, row_data
from .models import Appointment, Visit
from apps.people.access import check, is_admin, person_for


def _visits_tab(person_pk):
    return f"{reverse('people:detail', args=[person_pk])}?tab=visits"


def _services_for(visit):
    used = visit.items.exclude(service=None).values_list("service_id", flat=True) if visit.pk else []
    return Service.objects.filter(Q(active=True) | Q(pk__in=used)).select_related("category")


def _page(request, person, visit):
    """One page for the whole visit: date, status and treatments, saved with one button."""
    services_qs = _services_for(visit)
    legacy = bool(visit.pk) and visit.items.exists()  # made before 2026-10-26: keeps its treatment rows
    form = VisitForm(request.POST or None, instance=visit, prefix="v", person=person, legacy=legacy)
    items = ItemFormSet(request.POST or None if legacy else None, prefix="items", initial=item_initial(visit),
                        form_kwargs={"services_qs": services_qs})
    seen = live.fingerprint(Visit.all_objects.filter(pk=visit.pk).values_list("updated_at", flat=True).first()) if visit.pk else ""
    if request.method == "POST" and seen and live.changed_since(request, seen):
        messages.error(request, live.conflict_message(visit))
    elif request.method == "POST":
        if form.is_valid() and (not legacy or items.is_valid()):
            try:
                with transaction.atomic():
                    saved = form.save(commit=False)
                    if not legacy and saved.quotation_version_id:  # the price comes from the preventiv
                        saved.currency, saved.discount = saved.quotation_version.currency, 0
                    services.save_visit(saved, row_data(items) if legacy else [])
            except ValidationError as exc:
                messages.error(request, errors_text(exc))
            else:
                messages.success(request, _("Visit saved."))
                return redirect(_visits_tab(person.pk))
        else:
            messages.error(request, _("Please check the highlighted fields. Nothing was saved."))
    return render(request, "visits/visit_form.html", {
        "person": person, "visit": visit, "form": form, "items": items, "appointment_form": AppointmentForm(), "seen_version": seen,
        "legacy": legacy, "has_preventivi": form.fields["quotation_version"].queryset.exists(),
        "price_data": services.price_data(person, form["currency"].value() or visit.currency, services_qs),
        "nav_active": "patients" if person.is_patient else "leads",
    })


def create(request, person_pk):
    person = person_for(request, person_pk)
    visit = Visit(person=person, number=services.next_number(person), currency=ClinicSettings.get().default_currency,
                  is_sample=person.is_sample)
    return _page(request, person, visit)


def edit(request, pk):
    visit = get_object_or_404(Visit.all_objects.select_related("person"), pk=pk)
    return _page(request, check(request, visit.person), visit)


@require_POST
def done(request, pk):
    visit = get_object_or_404(Visit, pk=pk)
    check(request, visit.person)
    services.mark_done(visit)
    messages.success(request, _("%(visit)s marked as done.") % {"visit": visit.label})
    return redirect(_visits_tab(visit.person_id))


@require_POST
def archive(request, pk):
    visit = get_object_or_404(Visit.all_objects, pk=pk)
    check(request, visit.person)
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
    check(request, version.quotation.person)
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
    check(request, visit.person)
    language = request.GET.get("lang") if request.GET.get("lang") in ("it", "en") else None
    disposition = "attachment" if request.GET.get("download") else "inline"
    response = HttpResponse(pdf.render_pdf(visit, language), content_type="application/pdf")
    response["Content-Disposition"] = f'{disposition}; filename="{pdf.filename(visit)}"'
    response["Cache-Control"] = "private, no-store"
    return response


def appointment_edit(request, visit_pk=None, pk=None):
    """Add an appointment to a visit, or change / move one (status: planned, done, no-show, cancelled)."""
    appointment = get_object_or_404(Appointment.objects.select_related("visit__person"), pk=pk) if pk else None
    visit = appointment.visit if appointment else get_object_or_404(Visit, pk=visit_pk)
    check(request, visit.person)
    form = AppointmentForm(request.POST or None, instance=appointment or Appointment(visit=visit))
    if request.method == "POST" and form.is_valid():
        saved = form.save()
        services.appointment_saved(saved)
        messages.success(request, _("Appointment saved."))
        return redirect(next_url(request, reverse("visits:edit", args=[visit.pk]) + "#appointments"))
    return render(request, "visits/appointment_form.html", {"form": form, "visit": visit, "appointment": appointment,
                                                            "person": visit.person, "next": request.GET.get("next", "")})


@require_POST
def appointment_status(request, pk):
    """One tap from the visit page or the calendar: done, no-show or cancelled."""
    appointment = get_object_or_404(Appointment.objects.select_related("visit__person"), pk=pk)
    check(request, appointment.visit.person)
    if request.POST.get("status") in Appointment.Status.values:
        appointment.status = request.POST["status"]
        appointment.save()
        services.appointment_saved(appointment)
    return redirect(next_url(request, reverse("visits:edit", args=[appointment.visit_id]) + "#appointments"))


def calendar(request):
    """The clinic's week: visits, appointments and calls / video calls. On a phone it reads day by day.
    ?doctor=<id> shows one doctor's schedule (Klinika, 2026-12-10)."""
    from datetime import date, timedelta

    from django.utils import timezone

    try:
        start = date.fromisoformat(request.GET.get("week", ""))
    except ValueError:
        start = timezone.localdate()
    monday = start - timedelta(days=start.weekday())
    from apps.clinic.models import Doctor

    doctors = list(Doctor.objects.filter(active=True))
    from apps.clinic.models import doctor_of

    wanted = request.GET["doctor"] if "doctor" in request.GET else str(getattr(doctor_of(request.user), "pk", ""))
    doctor = next((d for d in doctors if str(d.pk) == wanted), None)  # a doctor's own login opens on their schedule
    return render(request, "visits/calendar.html", {
        "days": services.calendar_week(monday, doctor=doctor, local_only=not is_admin(request.user)), "monday": monday, "today": timezone.localdate(),
        "prev": monday - timedelta(days=7), "next": monday + timedelta(days=7), "nav_active": "calendar",
        "doctors": doctors, "doctor": doctor,
    })
