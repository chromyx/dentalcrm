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
from apps.clinic import hours
from apps.core import live
from apps.core.http import next_url
from apps.core.models import ClinicSettings
from apps.people.models import Person
from apps.quotations.forms import errors_text
from apps.quotations.models import QuotationVersion

from . import pdf, services
from .forms import AppointmentForm, BookForm, ItemFormSet, VisitForm, item_initial, row_data
from .models import Appointment, Visit
from apps.people.access import check, is_admin, person_for, visible_people


def _visits_tab(person_pk):
    return f"{reverse('people:detail', args=[person_pk])}?tab=visits"


def _services_for(visit):
    used = visit.items.exclude(service=None).values_list("service_id", flat=True) if visit.pk else []
    return Service.objects.filter(Q(active=True) | Q(pk__in=used)).select_related("category")


def _doctors_for(visit):
    from apps.clinic.models import Doctor

    used = visit.items.exclude(doctor=None).values_list("doctor_id", flat=True) if visit.pk else []
    return Doctor.objects.filter(Q(active=True) | Q(pk__in=used))


def _page(request, person, visit):
    """One page for the whole visit: date, status and treatments, saved with one button."""
    services_qs = _services_for(visit)
    doctors_qs = _doctors_for(visit)
    legacy = bool(visit.pk) and visit.items.exists()  # made before 2026-10-26: keeps its treatment rows
    form = VisitForm(request.POST or None, instance=visit, prefix="v", person=person, legacy=legacy)
    items = ItemFormSet(request.POST or None if legacy else None, prefix="items", initial=item_initial(visit),
                        form_kwargs={"services_qs": services_qs, "doctors_qs": doctors_qs})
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
                    services.save_visit(saved, row_data(items) if legacy else [],
                                        fill_prices=saved.is_priced)  # G8: awaiting its price stays unpriced
            except ValidationError as exc:
                messages.error(request, errors_text(exc))
            else:
                messages.success(request, _("Visit saved."))
                return redirect(_visits_tab(person.pk))
        else:
            messages.error(request, _("Please check the highlighted fields. Nothing was saved."))
    return render(request, "visits/visit_form.html", {
        "person": person, "visit": visit, "form": form, "items": items, "appointment_form": AppointmentForm(), "seen_version": seen,
        "legacy": legacy, "two_doctors": doctors_qs.count() > 1, "has_preventivi": form.fields["quotation_version"].queryset.exists(),
        "price_data": services.price_data(person, form["currency"].value() or visit.currency, services_qs),
        "nav_active": "patients" if person.is_patient else "leads",
    })


def create(request, person_pk):
    person = person_for(request, person_pk)
    from apps.core import modules

    if not modules.on("preventiva"):  # P2e: this old form prices a visit from a preventiv; without one, Klinika's visit
        return redirect("clinic:register_for", person_pk=person.pk)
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
def plan_line(request, line_pk):
    """Treatment plan → "+ Next visit" (B6)."""
    from apps.quotations.models import QuotationLine

    line = get_object_or_404(QuotationLine.objects.select_related("version__quotation__person"), pk=line_pk)
    person = check(request, line.version.quotation.person)
    try:
        visit = services.plan_line_to_visit(person, line)
    except ValidationError as exc:
        messages.error(request, errors_text(exc))
    else:
        messages.success(request, _("Added to %(visit)s.") % {"visit": visit.label})
    return redirect(_visits_tab(person.pk))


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
    form, outside = AppointmentForm(request.POST or None, instance=appointment or Appointment(visit=visit)), False
    if request.method == "POST" and form.is_valid():
        page_version = request.POST.get("version") if appointment else None
        try:  # K1b: no double booking; a page opened before another desk changed it saves nothing
            wanted = form.save(commit=False)
            try:
                services.save_appointment(wanted, page_version)
            except hours.OutsideHours:  # ID6: only the doctor can agree to it
                outside = True
                if "ask" not in request.POST:
                    raise
                hours.ask(visit.person, visit.doctor, wanted, request.user, visit=visit, page_version=page_version)
                messages.success(request, _("Sent to the doctor. Nothing is booked until the doctor agrees."))
                return redirect("clinic:doctor_requests")
        except ValidationError as exc:
            form.add_error(None, exc)
        else:
            messages.success(request, _("Appointment saved."))
            return redirect(next_url(request, reverse("visits:edit", args=[visit.pk]) + "#appointments"))
    return render(request, "visits/appointment_form.html", {"form": form, "visit": visit, "appointment": appointment,
                                                            "person": visit.person, "next": request.GET.get("next", ""),
                                                            "outside": outside,
                                                            "version": services.version(appointment) if appointment else ""})


@require_POST
def appointment_move(request, pk):
    """Calendar → drag an appointment onto another day (same time)."""
    from datetime import date

    appointment = get_object_or_404(Appointment.objects.select_related("visit__person"), pk=pk)
    check(request, appointment.visit.person)
    try:
        day = date.fromisoformat(request.POST.get("date", ""))
    except ValueError:
        return HttpResponse(status=400)
    try:
        try:
            services.move_appointment(appointment, day)
        except hours.OutsideHours as exc:  # ID6: the calendar offers to ask the doctor
            if "ask" not in request.POST:
                return HttpResponse(" ".join(exc.messages), status=409, headers={"X-Ask-Doctor": "1"},
                                    content_type="text/plain; charset=utf-8")
            hours.ask(appointment.visit.person, appointment.visit.doctor, appointment, request.user, visit=appointment.visit)
            return HttpResponse(_("Sent to the doctor. Nothing is booked until the doctor agrees."), status=202,
                                content_type="text/plain; charset=utf-8")
    except ValidationError as exc:  # K1b: a clash: not moved, the calendar says why
        return HttpResponse(" ".join(exc.messages), status=409, content_type="text/plain; charset=utf-8")
    return HttpResponse(status=204)


@require_POST
def appointment_status(request, pk):
    """One tap from the visit page or the calendar: done, no-show or cancelled."""
    appointment = get_object_or_404(Appointment.objects.select_related("visit__person"), pk=pk)
    check(request, appointment.visit.person)
    if request.POST.get("status") in Appointment.Status.values and request.POST["status"] != appointment.status:
        appointment.status = request.POST["status"]
        try:  # K1b: cancelling frees the time; planning it again checks it is still free
            services.save_appointment(appointment)
        except ValidationError as exc:
            messages.error(request, " ".join(exc.messages))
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
    from apps.finance.services import own_doctors

    doctors = list(Doctor.objects.filter(active=True))
    from apps.clinic.models import doctor_of

    wanted = request.GET["doctor"] if "doctor" in request.GET else str(getattr(doctor_of(request.user), "pk", ""))
    doctor = next((d for d in doctors if str(d.pk) == wanted), None)  # a doctor's own login opens on their schedule
    from apps.core import modules

    # calls, flights and pickups are the international work: Admins only, and only while Travel is in the plan (P2c)
    days = services.calendar_week(monday, doctor=doctor, local_only=not is_admin(request.user) or not modules.on("travel"))
    colours = {d.pk: n % 6 for n, d in enumerate(doctors)}  # each doctor keeps one colour on the calendar
    appointments = [i for day in days for i in day["items"] if i["kind"] == "appointment"]
    own = own_doctors({i["obj"].visit.person_id for i in appointments})
    own_names = Doctor.objects.in_bulk(set(own.values()))
    for item in appointments:
        visit = item["obj"].visit
        item["colour"] = colours.get(visit.doctor_id)
        if own.get(visit.person_id) not in (None, visit.doctor_id):  # owner, 2026-12-12: whose patient it is
            item["own_doctor"] = own_names[own[visit.person_id]]
    notes = hours.day_notes(doctors, [day["date"] for day in days])  # ID6: hours, absences, requests to the doctor
    asked = [r for r in hours.waiting(request).order_by("starts_at") if doctor is None or r.doctor_id == doctor.pk]
    for day in days:
        day["away"] = [(d, notes[day["date"]][d.pk]["text"]) for d in ([doctor] if doctor else doctors)
                       if notes[day["date"]].get(d.pk, {}).get("away")]
        day["asked"] = [r for r in asked if timezone.localtime(r.starts_at).date() == day["date"]]
    if "day" in request.GET:  # one day, one column per doctor (for the reception desk, and to print)
        one = next(d for d in days if d["date"] == start)
        columns = [{"doctor": d, "colour": colours[d.pk], "note": notes[start].get(d.pk),
                    "asked": [r for r in one["asked"] if r.doctor_id == d.pk], "items": [i for i in one["items"] if i["kind"] == "appointment"
                                                                     and i["obj"].visit.doctor_id == d.pk]}
                   for d in ([doctor] if doctor else doctors)]
        rest = [i for i in one["items"] if i["kind"] != "appointment" or i["obj"].visit.doctor_id not in colours
                or (doctor and i["obj"].visit.doctor_id != doctor.pk)]
        return render(request, "visits/day.html", {
            "day": one, "columns": columns, "rest": rest, "doctor": doctor, "today": timezone.localdate(),
            "prev": start - timedelta(days=1), "next": start + timedelta(days=1), "nav_active": "calendar"})
    return render(request, "visits/calendar.html", {
        "days": days, "monday": monday, "today": timezone.localdate(),
        "prev": monday - timedelta(days=7), "next": monday + timedelta(days=7), "nav_active": "calendar",
        "requests_waiting": hours.waiting(request).count(), "requests_to_tell": hours.to_tell(request).count(),
        "doctors": doctors, "doctor": doctor, "key": [(d, colours[d.pk]) for d in doctors] if len(doctors) > 1 else [],
    })


def book(request):
    """Calendar → "+" on a day: find the patient, then the time, doctor and what (owner, 2026-12-11)."""
    from datetime import date, datetime

    from django.utils import timezone

    try:
        day = date.fromisoformat(request.GET.get("date", ""))
    except ValueError:
        day = timezone.localdate()
    person = person_for(request, request.GET["person"]) if request.GET.get("person", "").isdigit() else None
    if person is None:
        from apps.people.views import _search

        q = request.GET.get("q", "").strip()
        found = visible_people(request, _search(Person.objects.filter(patient__isnull=False), q)).order_by("first_name", "last_name")[:20] if q else []
        return render(request, "visits/book.html", {"day": day, "q": q, "found": found, "nav_active": "calendar"})
    start = timezone.make_aware(datetime.combine(day, datetime.strptime("09:00", "%H:%M").time()))
    form = BookForm(request.POST or None, initial={"starts_at": start, "doctor": request.GET.get("doctor") or None})
    outside = False
    if request.method == "POST" and form.is_valid():
        try:
            wanted = form.save(commit=False)
            try:
                services.book(person, wanted, form.cleaned_data["doctor"])
            except hours.OutsideHours:  # ID6: only the doctor can agree to it
                outside = True
                if "ask" not in request.POST:
                    raise
                hours.ask(person, form.cleaned_data["doctor"], wanted, request.user)
                messages.success(request, _("Sent to the doctor. Nothing is booked until the doctor agrees."))
                return redirect("clinic:doctor_requests")
        except ValidationError as exc:  # K1b: the time is taken (doctor, chair or patient): nothing was saved
            form.add_error(None, exc)
        else:
            messages.success(request, _("Appointment saved."))
            when = timezone.localtime(form.cleaned_data["starts_at"]).date()
            return redirect(next_url(request, f"{reverse('visits:calendar')}?week={when:%Y-%m-%d}"))  # from a chart: back to it
    return render(request, "visits/book.html", {"day": day, "person": person, "form": form, "outside": outside,
                                                "nav_active": "calendar"})


@require_POST
def treatment_plan_new(request, person_pk):
    """K1a: an optional treatment plan in phases, from the Visits tab (any role that can open the patient)."""
    person = person_for(request, person_pk)
    try:
        services.new_treatment_plan(person, request.POST.get("title", ""), request.POST.get("phases", ""),
                                    request.POST.get("request_key") or None)
    except ValidationError as exc:
        messages.error(request, errors_text(exc))
    else:
        messages.success(request, _("Treatment plan saved. It charges nothing: money comes from its visits."))
    return redirect(_visits_tab(person.pk))


@require_POST
def treatment_plan(request, pk):
    """K1a: one plan's buttons: + phase, accept / complete / reopen a phase, link or remove one of the patient's visits."""
    from .models import TreatmentPlan

    plan = get_object_or_404(TreatmentPlan.objects.select_related("person"), pk=pk)
    person = check(request, plan.person)
    action = request.POST.get("action", "")
    try:
        if action == "add_phase":
            services.add_phase(plan, request.POST.get("title", ""), request.POST.get("request_key") or None)
        else:
            phase = get_object_or_404(plan.phases, pk=request.POST.get("phase") or 0)
            if action in services.NEXT_STATUS:
                services.set_phase_status(phase, action)
            elif action in ("link", "unlink") and str(request.POST.get("visit", "")).isdigit():
                (services.link_visit if action == "link" else services.unlink_visit)(phase, int(request.POST["visit"]))
            else:
                raise ValidationError(_("Choose a visit."))
    except ValidationError as exc:
        messages.error(request, errors_text(exc))
    return redirect(_visits_tab(person.pk))
