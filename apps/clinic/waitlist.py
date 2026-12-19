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
from .hours import problem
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


def available(entry, slot, config, now, by_message=True):
    from .messaging import channels
    if (not entry.active or entry.person.is_archived or not entry.doctor.active
            or entry.person_id == slot.visit.person_id or slot.visit.is_archived
            or slot.status != Appointment.Status.CANCELLED or slot.starts_at <= now
            or slot.visit.doctor_id != entry.doctor_id or entry.minutes > slot.duration_minutes
            or timezone.localdate(slot.starts_at) > entry.until or (slot.chair_id and not slot.chair.active)
            or not config.active or (by_message and not channels(entry.person, config))):
        return False
    if problem(entry.doctor, slot.starts_at, entry.minutes):  # ID6: never offer a time the doctor is away
        return False
    trial = Appointment(visit=Visit(person=entry.person, doctor=entry.doctor), chair=slot.chair,
                        starts_at=slot.starts_at, duration_minutes=entry.minutes)
    return not services.clashes(trial)


def valid(offer, config, now, by_message=True):
    """by_message=False: staff speak with the patient, who may say yes by phone after withdrawing a channel."""
    return (not offer.outcome and offer.expires > now and offer.start == offer.source.starts_at
            and available(offer.entry, offer.source, config, now, by_message))


def told(offer):
    """The offer left (or may have left) for the patient, so it is theirs until it expires."""
    return Message.objects.filter(key=f"wait:{offer.pk}", status__in=["sending", "sent", "delivered", "unknown"]).exists()


def lock_settings():
    return MessagingSettings.objects.select_for_update().get(pk=MessagingSettings.get().pk)


def reconcile_merge(keep, drop, user):
    """Resolve duplicate active entries before the patient merge moves their history."""
    now = timezone.now()
    entries = WaitEntry.objects.filter(person__in=(keep, drop), active=True)
    for entry in entries.filter(person=drop).order_by("pk"):
        other = entries.filter(person=keep, doctor_id=entry.doctor_id).first()
        if other is None:
            continue
        open_offers = {
            offer.entry_id: offer
            for offer in WaitOffer.objects.filter(entry__in=(entry, other), outcome="")
        }
        # The sender uses a row lock to claim a message. Keep its status stable until the merge commits.
        keys = [f"wait:{offer.pk}" for offer in open_offers.values()]
        list(Message.objects.select_for_update().filter(key__in=keys).order_by("pk").values_list("pk", flat=True))
        promised = [offer for offer in open_offers.values() if offer.expires > now and told(offer)]
        if len(promised) > 1:
            raise ValidationError(_("Both files have a waiting-list offer. Resolve one in the waiting list, then merge again."))
        if promised:
            winner_id = promised[0].entry_id
        else:
            # Keep the oldest still-current request, including its original duration and queue position.
            today = timezone.localdate(now)
            winner_id = min((entry, other), key=lambda e: (e.until < today, e.joined, e.pk)).pk
        duplicate = other if winner_id == entry.pk else entry
        duplicate.active = False
        duplicate.save(update_fields=["active"])
        if offer := open_offers.get(duplicate.pk):
            offer.outcome = "expired" if offer.expires <= now else "withdrawn"
            offer.handled_by = user
            offer.save(update_fields=["outcome", "handled_by"])


def offers():
    return WaitOffer.objects.select_related("source__visit", "source__chair", "entry__person", "entry__doctor")


def row(offer):
    return {f"wait:{offer.pk}": dict(person=offer.entry.person, kind=Message.Kind.WAIT,
                                    due_at=offer.created, expires_at=offer.expires)}


def end_old(entries, today):
    """Row by row: these tables are in the history, and update() would pass it by."""
    for entry in entries.filter(active=True, until__lt=today):
        entry.active = False
        entry.save(update_fields=["active"])


def allowed():
    """Offers are made and sent: the clinic's switch (A3, checked when the job runs, so queued ones stop too) and,
    on a live copy, WAITLIST_LIVE."""
    from apps.core import modules

    return modules.on("waitlist") and (not settings.MESSAGES_LIVE or getattr(settings, "WAITLIST_LIVE", False))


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
    end_old(WaitEntry.objects.all(), timezone.localdate(now))
    wanted, busy, held = {}, set(), []
    for offer in offers().filter(outcome="").select_for_update(of=("self",)):
        by_message = valid(offer, config, now)
        if not by_message and not (told(offer) and valid(offer, config, now, by_message=False)):
            offer.outcome = "expired" if offer.expires <= now else "unavailable"
            offer.save(update_fields=["outcome"])
            continue
        busy.add(offer.entry.person_id)
        held.append(offer.source)
        if by_message:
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
            lock_settings()
            person = person_for(request, person.pk)
            end_old(WaitEntry.objects.filter(person=person), timezone.localdate())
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
    config = lock_settings()
    action = request.POST.get("action")
    if action == "leave":
        entry = get_object_or_404(visible_people(request, WaitEntry.objects.all(), "person__"), pk=pk)
        entry.active = False
        entry.save(update_fields=["active"])
        for offer in WaitOffer.objects.select_for_update().filter(entry=entry, outcome=""):
            offer.outcome, offer.handled_by = "withdrawn", request.user
            offer.save(update_fields=["outcome", "handled_by"])
        return redirect("clinic:waitlist")
    offer = get_object_or_404(visible_people(request, offers(), "entry__person__").select_for_update(of=("self",)), pk=pk)
    if not offer.outcome and action == "decline":
        offer.outcome = "declined"
    elif (action == "accept" and request.POST.get("confirmed") == "yes"
          and allowed() and valid(offer, config, timezone.now(), by_message=False)):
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
