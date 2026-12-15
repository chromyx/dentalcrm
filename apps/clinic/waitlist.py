"""One timed offer at a time. No details from the previous patient enter the new visit."""
from datetime import timedelta

from django import forms
from django.conf import settings
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.translation import gettext as _, gettext_lazy
from django.views.decorators.http import require_POST

from apps.people.access import person_for, visible_people
from apps.visits import services
from apps.visits.models import Appointment, Visit
from .models import Doctor, Message, MessagingSettings, WaitEntry, WaitOffer


class Join(forms.Form):
    doctor = forms.ModelChoiceField(Doctor.objects.filter(active=True), label=gettext_lazy("Doctor"))
    minutes = forms.IntegerField(min_value=5, max_value=480, initial=30, label=gettext_lazy("Duration in minutes"))
    until = forms.DateField(widget=forms.DateInput(attrs={"type": "date"}), label=gettext_lazy("Wait until"))
    consent = forms.BooleanField(label=gettext_lazy("Patient requested waiting list offers"))

    def clean_until(self):
        day = self.cleaned_data["until"]
        if day < timezone.localdate():
            raise forms.ValidationError(_("Choose a future date."))
        return day


def available(entry, slot, config, now):
    from .messaging import channels
    if (not entry.active or entry.person.is_archived or not entry.doctor.active
            or entry.person_id == slot.visit.person_id or slot.visit.is_archived
            or slot.status != Appointment.Status.CANCELLED or slot.starts_at <= now
            or slot.visit.doctor_id != entry.doctor_id or entry.minutes > slot.duration_minutes
            or timezone.localdate(slot.starts_at) > entry.until or (slot.chair_id and not slot.chair.active)
            or not config.active or not channels(entry.person, config)):
        return False
    trial = Appointment(visit=Visit(person=entry.person, doctor=entry.doctor), chair=slot.chair,
                        starts_at=slot.starts_at, duration_minutes=entry.minutes)
    return not services.clashes(trial)


def valid(offer, config, now):
    return (not offer.outcome and offer.expires > now and offer.start == offer.source.starts_at
            and available(offer.entry, offer.source, config, now))


def offers():
    return WaitOffer.objects.select_related("source__visit", "source__chair", "entry__person", "entry__doctor")


def row(offer):
    return {f"wait:{offer.pk}": dict(person=offer.entry.person, kind=Message.Kind.WAIT,
                                    due_at=offer.created, expires_at=offer.expires)}


def allowed():
    return not settings.MESSAGES_LIVE or getattr(settings, "WAITLIST_LIVE", False)


def message_rows(message, config, now):
    if not allowed():
        return {}
    offer = offers().filter(pk=int(message.key.split(":")[1]), entry__person_id=message.person_id).first()
    return row(offer) if offer and valid(offer, config, now) else {}


@transaction.atomic
def plan(config, now):
    from .messaging import in_hours
    if not allowed() or not WaitEntry.objects.filter(active=True).exists():
        return {}
    config = MessagingSettings.objects.select_for_update().get(pk=config.pk)
    WaitEntry.objects.filter(active=True, until__lt=timezone.localdate(now)).update(active=False)
    wanted, busy, held = {}, set(), []
    for offer in offers().filter(outcome="").select_for_update(of=("self",)):
        if not valid(offer, config, now):
            offer.outcome = "expired" if offer.expires <= now else "unavailable"
            offer.save(update_fields=["outcome"])
            continue
        busy.add(offer.entry.person_id)
        held.append(offer.source)
        wanted.update(row(offer))
    if not in_hours(config, now):
        return wanted
    slots = Appointment.objects.filter(status="cancelled", starts_at__gt=now + timedelta(minutes=5),
                                       visit__doctor__active=True).select_related("visit", "chair")
    for slot in slots:
        if any((s.visit.doctor_id == slot.visit.doctor_id or (s.chair_id and s.chair_id == slot.chair_id))
               and s.starts_at < slot.ends_at and s.ends_at > slot.starts_at for s in held):
            continue
        if WaitOffer.objects.filter(source=slot, start=slot.starts_at, outcome="accepted").exists():
            continue
        candidates = (WaitEntry.objects.filter(active=True, doctor_id=slot.visit.doctor_id,
                                              minutes__lte=slot.duration_minutes)
                      .exclude(person_id__in=busy).exclude(pk__in=WaitOffer.objects.filter(
                          source=slot, start=slot.starts_at).values("entry_id"))
                      .select_related("doctor", "person").order_by("joined", "pk"))
        for entry in candidates:
            if not available(entry, slot, config, now):
                continue
            offer = WaitOffer.objects.create(source=slot, entry=entry, start=slot.starts_at, created=now,
                                             expires=min(now + timedelta(minutes=30), slot.starts_at))
            busy.add(entry.person_id)
            held.append(slot)
            wanted.update(row(offer))
            break
    return wanted


def index(request):
    person = person_for(request, request.GET["person"]) if request.GET.get("person") else None
    form = Join(request.POST if request.method == "POST" else None)
    if person and form.is_valid():
        data = form.cleaned_data
        with transaction.atomic():
            WaitEntry.objects.filter(person=person, active=True, until__lt=timezone.localdate()).update(active=False)
            entry, created = WaitEntry.objects.get_or_create(person=person, doctor=data["doctor"], active=True,
                defaults={"minutes": data["minutes"], "until": data["until"]})
        messages.info(request, _("Saved.") if created else _("Already waiting for this doctor."))
        return redirect("clinic:waitlist")
    entries = visible_people(request, WaitEntry.objects.filter(active=True, until__gte=timezone.localdate()), "person__")
    visible = visible_people(request, offers(), "entry__person__")
    recovered = visible.filter(outcome="accepted", booked__status="done", booked__visit__status="done",
                               booked__visit__archived_at=None).aggregate(n=Sum("booked__duration_minutes"))["n"] or 0
    return render(request, "clinic/waitlist.html", {
        "nav_active": "clinic", "form": form, "patient": person,
        "entries": entries.select_related("person", "doctor").order_by("joined"),
        "offers": visible.filter(outcome="", expires__gt=timezone.now(), entry__active=True).order_by("expires"),
        "recovered": recovered, "live": settings.MESSAGES_LIVE and allowed()})


@require_POST
@transaction.atomic
def decide(request, pk):
    config = MessagingSettings.get()
    MessagingSettings.objects.select_for_update().get(pk=config.pk)
    action = request.POST.get("action")
    if action == "leave":
        entry = get_object_or_404(visible_people(request, WaitEntry.objects.all(), "person__"), pk=pk)
        entry.active = False
        entry.save(update_fields=["active"])
        WaitOffer.objects.filter(entry=entry, outcome="").update(outcome="withdrawn", handled_by=request.user)
        return redirect("clinic:waitlist")
    offer = get_object_or_404(visible_people(request, offers(), "entry__person__").select_for_update(of=("self",)), pk=pk)
    if not offer.outcome and action == "decline":
        offer.outcome = "declined"
    elif (action == "accept" and request.POST.get("confirmed") == "yes"
          and allowed() and valid(offer, config, timezone.now())):
        e = offer.entry
        try:
            visit = services.book(e.person, Appointment(starts_at=offer.start, duration_minutes=e.minutes,
                                                        chair=offer.source.chair), e.doctor)
        except ValidationError as exc:
            messages.error(request, " ".join(exc.messages))
            return redirect("clinic:waitlist")
        offer.booked = visit.appointments.get()
        offer.outcome = "accepted"
        e.active = False
        e.save(update_fields=["active"])
    else:
        messages.error(request, _("Check patient confirmation and slot availability."))
        return redirect("clinic:waitlist")
    offer.handled_by = request.user
    offer.save()
    messages.success(request, _("Saved."))
    return redirect("clinic:waitlist")
