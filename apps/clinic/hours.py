"""ID6: each doctor's weekly hours and absences, and the doctor's answer to a booking outside them.

A doctor with no hours filled in can be booked at any time. Outside the hours, in a break or during an absence nothing
is booked: staff send the doctor a request and the doctor agrees or declines (owner, 2026-12-16). A request holds no
slot and changes no appointment, so the patient hears nothing until the doctor agrees; then it is checked and booked
like any other appointment (visits.services.save_appointment)."""

from datetime import date, datetime, time, timedelta

from django import forms
from django.conf import settings
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone, translation
from django.utils.translation import gettext as _, gettext_lazy
from django.views.decorators.http import require_POST

from apps.accounts import privileges
from apps.people.access import admin_only, visible_people

from .models import Absence, Doctor, DoctorRequest, WorkingHours, doctor_of


class OutsideHours(ValidationError):
    """The doctor does not work then: not booked, but staff may ask the doctor."""


# ---------- the rule ----------

def midnight(day):
    return timezone.make_aware(datetime.combine(day, time.min))


def spans(blocks):
    return ", ".join(f"{b.start:%H:%M}–{b.end:%H:%M}" for b in blocks)


def problem(doctor, start, minutes):
    """Why this doctor cannot simply be booked then, or ""."""
    if doctor is None:
        return ""
    end = start + timedelta(minutes=minutes)
    away = Absence.objects.filter(doctor=doctor, starts_at__lt=end, ends_at__gt=start).first()
    if away:
        return _("absent %(when)s") % {"when": away.when}
    blocks = list(WorkingHours.objects.filter(doctor=doctor))
    if not blocks:
        return ""
    local, finish = timezone.localtime(start), timezone.localtime(end)
    today = [b for b in blocks if b.weekday == local.weekday()]
    if local.date() == finish.date() and any(b.start <= local.time() and finish.time() <= b.end for b in today):
        return ""
    return _("works %(hours)s") % {"hours": spans(today)} if today else _("does not work that day")


def check(doctor, start, minutes):
    """For times still to come: an appointment written down afterwards is not questioned."""
    if start > timezone.now() and (why := problem(doctor, start, minutes)):
        raise OutsideHours(_("%(doctor)s is not available on %(when)s (%(why)s). To book it anyway, ask the doctor from "
                             "the calendar. Nothing was saved.")
                           % {"doctor": doctor, "when": f"{timezone.localtime(start):%d.%m %H:%M}", "why": why})


def day_notes(doctors, days):
    """For the calendar: {day: {doctor id: {"text", "away"}}}, that day's hours or the absence."""
    blocks, notes = {}, {day: {} for day in days}
    for b in WorkingHours.objects.filter(doctor__in=doctors):
        blocks.setdefault(b.doctor_id, {}).setdefault(b.weekday, []).append(b)
    away = list(Absence.objects.filter(doctor__in=doctors, starts_at__lt=midnight(days[-1] + timedelta(days=1)),
                                       ends_at__gt=midnight(days[0])))
    for day in days:
        for doctor_id, week in blocks.items():
            notes[day][doctor_id] = {"text": spans(week.get(day.weekday(), [])) or _("does not work that day"), "away": False}
        for a in away:
            if a.starts_at < midnight(day + timedelta(days=1)) and a.ends_at > midnight(day):
                notes[day][a.doctor_id] = {"text": _("absent %(when)s") % {"when": a.when}, "away": True}
    return notes


# ---------- requests to the doctor ----------

def _visible(request):
    """The requests this login may see; a doctor's own login: only theirs."""
    rows = visible_people(request, DoctorRequest.objects.all(), "person__")
    me = doctor_of(request.user)
    return (rows.filter(doctor=me) if me else rows).select_related("person", "doctor", "chair", "appointment", "asked_by",
                                                                  "answered_by")


def waiting(request):
    return _visible(request).filter(outcome="", starts_at__gt=timezone.now())


def to_tell(request):
    """Declined, or not answered before the time came: staff still have to tell the patient."""
    return _visible(request).filter(Q(outcome="declined") | Q(outcome="", starts_at__lte=timezone.now()), told_at=None)


def _changed():
    return ValidationError(_("This request changed. Reload the queue and try again."))


@transaction.atomic
def ask(person, doctor, wanted, user, visit=None, page_version=None):
    """Keep the wanted appointment (a new one, or an existing one with its new time) as a request to its doctor. The
    same request sent twice is kept once; a time already taken is refused at once."""
    from apps.visits import services
    from apps.visits.models import Appointment, Visit

    services._calendar_lock({f"person:{person.pk}", f"doctor:{doctor.pk}"})
    if wanted.starts_at <= timezone.now():
        raise ValidationError(_("Choose a future time."))
    if wanted.pk:
        version = services.version(Appointment.objects.get(pk=wanted.pk))
        if page_version is not None and version != page_version:
            raise ValidationError(_("Someone changed this appointment meanwhile. Open it again: nothing was saved."))
        page_version = version
    trial = Appointment(pk=wanted.pk, visit=Visit(person=person, doctor=doctor), chair=wanted.chair,
                        starts_at=wanted.starts_at, duration_minutes=wanted.duration_minutes)
    if others := services.clashes(trial):
        raise ValidationError(services._clash_text(trial, others))
    fields = dict(starts_at=wanted.starts_at, duration_minutes=wanted.duration_minutes, chair=wanted.chair,
                  what=wanted.what, notes=wanted.notes)
    rows = DoctorRequest.objects.select_for_update().filter(outcome="", person=person)
    if same := rows.filter(doctor=doctor, appointment_id=wanted.pk, **fields).first():
        return same
    if wanted.pk:  # a newer wish for the same appointment replaces the one still waiting
        for older in rows.filter(appointment_id=wanted.pk):
            older.outcome, older.answered_at, older.answered_by = "withdrawn", timezone.now(), user
            older.save()
    row = DoctorRequest.objects.create(person=person, doctor=doctor, visit=visit, appointment_id=wanted.pk,
                                       appointment_version=page_version or "", asked_by=user, **fields)
    from .tasks import tell_doctor as task

    transaction.on_commit(lambda: task.delay(row.pk), robust=True)  # the page is the notice; the e-mail an extra
    return row


@transaction.atomic
def answer(pk, agree, user, by_doctor):
    """The doctor's answer. Agreeing books or moves the appointment now, under the calendar's locks; if the time was
    taken or the appointment changed meanwhile nothing is saved and the request keeps waiting."""
    from apps.visits import services
    from apps.visits.models import Appointment

    ref = DoctorRequest.objects.get(pk=pk)
    # the calendar's locks first, then the row: the order of a patient merge
    services._calendar_lock({f"person:{ref.person_id}", f"doctor:{ref.doctor_id}"}
                            | ({f"chair:{ref.chair_id}"} if ref.chair_id else set()))
    row = DoctorRequest.objects.select_for_update().get(pk=pk)
    if row.outcome or row.person_id != ref.person_id:
        raise _changed()
    if agree:
        if row.starts_at <= timezone.now():
            raise ValidationError(_("This time has already passed."))
        if row.person.is_archived or not row.doctor.active:
            raise _changed()
        fields = dict(starts_at=row.starts_at, duration_minutes=row.duration_minutes, chair=row.chair, what=row.what,
                      notes=row.notes)
        visit = row.appointment.visit if row.appointment_id else row.visit
        if visit:
            a = row.appointment or Appointment(visit=visit)
            if visit.doctor_id != row.doctor_id or visit.is_archived or a.status != Appointment.Status.PLANNED:
                raise _changed()
            for name, value in fields.items():
                setattr(a, name, value)
            services.save_appointment(a, page_version=row.appointment_version if row.appointment_id else None, agreed=True)
            row.appointment = a
        else:
            row.appointment = services.book(row.person, Appointment(**fields), row.doctor, agreed=True).appointments.get()
    row.outcome = "agreed" if agree else "declined"
    row.answered_at, row.answered_by, row.by_doctor = timezone.now(), user, by_doctor
    row.save()
    return row


def tell_doctor(pk):
    """An e-mail to the doctor about a new request, when they have an address. Only the time, never the patient. Sent
    once, never again by itself: the request waits on the page whatever happens to the e-mail."""
    from django.core.mail import send_mail

    row = DoctorRequest.objects.select_related("doctor").filter(pk=pk, outcome="").first()
    if row is None or not row.doctor.email or not settings.MESSAGES_LIVE:
        return False
    with translation.override("sq"):
        when = f"{timezone.localtime(row.starts_at):%d.%m.%Y %H:%M}"
        send_mail(_("Request outside your hours: %(when)s") % {"when": when},
                  _("You are asked to see a patient on %(when)s (%(minutes)s minutes), outside your hours. Open Klinika → "
                    "Requests to doctors to agree or decline.") % {"when": when, "minutes": row.duration_minutes},
                  None, [row.doctor.email])
    return True


def requests_page(request):
    """Klinika → Requests to doctors: what waits for the doctor, what staff must tell the patient, and the answers."""
    show = "closed" if request.GET.get("show") == "closed" else "open"
    closed = _visible(request).exclude(outcome="").order_by("-answered_at", "-pk")
    return render(request, "clinic/doctor_requests.html", {
        "show": show, "page": Paginator(closed, 30).get_page(request.GET.get("page")) if show == "closed" else None,
        "waiting": waiting(request).order_by("starts_at", "pk"), "to_tell": to_tell(request).order_by("starts_at", "pk"),
        "me": doctor_of(request.user), "admin": privileges.has(request.user, "schedule"), "nav_active": "clinic"})


def _by_doctor(request, row):
    """True: the doctor's own login, or their code typed on any login. False: an administrator answers for them."""
    from apps.finance.views import try_code

    if doctor_of(request.user) == row.doctor:
        return True
    if request.POST.get("code"):
        doctor, error = try_code(request)
        if doctor != row.doctor:
            raise ValidationError(error or _("This is not the code of %(doctor)s.") % {"doctor": row.doctor})
        return True
    if privileges.has(request.user, "schedule"):  # ID9: the Owner, or who holds it, answers for the doctor
        return False
    raise ValidationError(_("The doctor types their own code to answer."))


@require_POST
def request_action(request, pk):
    row = get_object_or_404(_visible(request), pk=pk)
    action = request.POST.get("action")
    try:
        if action in ("agree", "decline"):
            answer(pk, action == "agree", request.user, _by_doctor(request, row))
            messages.success(request, _("Booked.") if action == "agree" else _("Declined. The patient still has to be told."))
        else:
            _close(pk, action, request.user)
            messages.success(request, _("Saved."))
    except ValidationError as exc:
        messages.error(request, " ".join(exc.messages))
    return redirect("clinic:doctor_requests")


@transaction.atomic
def _close(pk, action, user):
    """Staff: take back a request still waiting, or note that the patient was told it is not possible."""
    row, now = DoctorRequest.objects.select_for_update().get(pk=pk), timezone.now()
    if action == "withdraw" and not row.outcome:
        row.outcome = "withdrawn"
    elif action == "told" and not row.told_at and (row.outcome == "declined" or (not row.outcome and row.starts_at <= now)):
        row.outcome, row.told_at = row.outcome or "expired", now
    else:
        raise _changed()
    if not row.answered_at:
        row.answered_at, row.answered_by = now, user
    row.save()


# ---------- Settings → Working hours (Admin), Calendar → Absences (any staff) ----------

class WeekForm(forms.Form):
    """Seven days, two blocks each: the gap between them is the break."""

    def __init__(self, *args, doctor, **kwargs):
        blocks, initial = {}, {}
        for b in WorkingHours.objects.filter(doctor=doctor):
            blocks.setdefault(b.weekday, []).append(b)
        for day, rows in blocks.items():
            for n, b in enumerate(rows):
                initial[f"d{day}_from{n}"], initial[f"d{day}_to{n}"] = b.start, b.end
        super().__init__(*args, initial=initial, **kwargs)
        self.doctor = doctor
        for day in range(7):
            for n in range(2):
                for side, label in (("from", _("From")), ("to", _("To"))):
                    self.fields[f"d{day}_{side}{n}"] = forms.TimeField(
                        required=False, widget=forms.TimeInput(attrs={"type": "time", "aria-label": label}, format="%H:%M"))

    def days(self):
        monday = date(2024, 1, 1)  # any Monday: only the weekday's name is shown
        return [{"date": monday + timedelta(days=day), "errors": self.errors.get(f"d{day}_from0"),
                 "blocks": [(self[f"d{day}_from{n}"], self[f"d{day}_to{n}"]) for n in range(2)]} for day in range(7)]

    def clean(self):
        data, self.rows = super().clean(), []
        for day in range(7):
            pairs = [(data.get(f"d{day}_from{n}"), data.get(f"d{day}_to{n}")) for n in range(2)]
            pairs = [p for p in pairs if p != (None, None)]
            times = [t for p in pairs for t in p]
            if None in times or any(a >= b for a, b in zip(times, times[1:])):
                self.add_error(f"d{day}_from0", _("Write both times, the earlier first; the second part starts after the break."))
            else:
                self.rows += [WorkingHours(doctor=self.doctor, weekday=day, start=a, end=b) for a, b in pairs]
        return data

    @transaction.atomic
    def save(self):
        from apps.visits.services import _calendar_lock

        _calendar_lock({f"doctor:{self.doctor.pk}"})  # a booking at this moment sees the old week or the new one, whole
        old = {(b.weekday, b.start, b.end): b for b in WorkingHours.objects.filter(doctor=self.doctor)}
        for row in self.rows:
            if not old.pop((row.weekday, row.start, row.end), None):
                row.save()
        for row in old.values():
            row.delete()


@admin_only
def hours_page(request):
    doctors = list(Doctor.objects.filter(active=True))
    doctor = next((d for d in doctors if str(d.pk) == request.GET.get("doctor")), doctors[0] if doctors else None)
    form = WeekForm(request.POST if request.method == "POST" else None, doctor=doctor) if doctor else None
    if request.method == "POST" and form and form.is_valid():
        form.save()
        messages.success(request, _("Saved."))
        return redirect(f"{request.path}?doctor={doctor.pk}")
    return render(request, "clinic/hours.html", {"doctors": doctors, "doctor": doctor, "form": form, "nav_active": "settings"})


class AbsenceForm(forms.Form):
    doctor = forms.ModelChoiceField(Doctor.objects.filter(active=True), label=gettext_lazy("Doctor"))
    first = forms.DateField(label=gettext_lazy("From day"), widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"))
    last = forms.DateField(label=gettext_lazy("To day"), required=False, help_text=gettext_lazy("Empty = only that day."),
                           widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"))
    start = forms.TimeField(label=gettext_lazy("From time"), required=False, help_text=gettext_lazy("Empty = the whole day."),
                            widget=forms.TimeInput(attrs={"type": "time"}, format="%H:%M"))
    end = forms.TimeField(label=gettext_lazy("To time"), required=False,
                          widget=forms.TimeInput(attrs={"type": "time"}, format="%H:%M"))

    def clean(self):
        data = super().clean()
        first, last, start, end = (data.get(k) for k in ("first", "last", "start", "end"))
        if not first or self.errors:
            return data
        last = last or first
        if last < first or last < timezone.localdate():
            raise ValidationError(_("The last day is before the first day, or already past."))
        if bool(start) != bool(end) or (start and (first != last or start >= end)):
            raise ValidationError(_("Times need both “from” and “to”, on one day only."))
        data["span"] = (tuple(timezone.make_aware(datetime.combine(first, t)) for t in (start, end)) if start
                        else (midnight(first), midnight(last + timedelta(days=1))))
        return data


def affected(absence):
    """The planned appointments inside an absence: they stay as they are until staff move or cancel them."""
    from apps.visits.models import Appointment

    rows = Appointment.objects.filter(visit__doctor_id=absence.doctor_id, status="planned", visit__archived_at=None,
                                      starts_at__lt=absence.ends_at, starts_at__gt=absence.starts_at - timedelta(days=1))
    return [a for a in rows.select_related("visit__person") if a.ends_at > max(absence.starts_at, timezone.now())]


def absences_page(request):
    """Calendar → Absences: any staff add one (a doctor calls in sick); the appointments inside it are listed."""
    form = AbsenceForm(request.POST or None, initial={"doctor": request.GET.get("doctor"), "first": timezone.localdate()})
    if request.method == "POST" and form.is_valid():
        from apps.visits.services import _calendar_lock

        doctor, (start, end) = form.cleaned_data["doctor"], form.cleaned_data["span"]
        with transaction.atomic():  # a booking at this moment either sees the absence or is listed inside it
            _calendar_lock({f"doctor:{doctor.pk}"})
            Absence.objects.get_or_create(doctor=doctor, starts_at=start, ends_at=end)
        messages.success(request, _("Saved."))
        return redirect("clinic:absences")
    rows = list(Absence.objects.filter(ends_at__gt=timezone.now()).select_related("doctor").order_by("starts_at", "pk"))
    for row in rows:
        inside = affected(row)
        row.seen = [a for a in inside if not a.visit.person.owner_only or request.user.is_superuser]
        row.hidden = len(inside) - len(row.seen)
    return render(request, "clinic/absences.html", {"form": form, "rows": rows, "nav_active": "calendar"})


@require_POST
def absence_remove(request, pk):
    get_object_or_404(Absence, pk=pk).archive()
    messages.success(request, _("Removed."))
    return redirect("clinic:absences")
