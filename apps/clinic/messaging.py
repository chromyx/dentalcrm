"""N1: automatic messages to patients (ROADMAP N1, PROVAT N01–N02). Every 5 minutes `run()` does three safe steps:

1. recover(): a message left "sending" by a worker that stopped becomes "result unknown": never sent again by itself.
   Delivery receipts still waiting for their message are applied (apply_receipts).
2. plan(): what should go is worked out from the calendar, finished visits and Klinika's reminders, one row per
   deadline (`key`: the appointment and its time, the visit, the reminder). What no longer should is cancelled, with the
   reason (moved, cancelled, paid, consent withdrawn…); a cancelled message that was never tried comes back by itself if
   it is wanted again (moved back, a refund reopened the debt, consent given again).
3. send_due(): inside the sending hours each due message is claimed by one worker (row lock, skip locked), checked
   again, handed to its channel's provider and its result kept: sent; retry later; surely failed → another channel the
   patient agreed to; unknown → staff decide (Klinika → Messages). Nothing here knows treatments or diagnoses.
"""

import hashlib
import hmac
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from django.db import transaction
from django.db.models import Exists, OuterRef, Q
from django.utils import timezone, translation
from django.utils.translation import gettext_lazy as _

from apps.audit import recorder
from apps.core import subscription
from apps.core.models import ClinicSettings
from apps.people.models import FollowUp, Person
from apps.quotations.templatetags.money import format_money
from apps.visits.models import Appointment, Visit

from . import providers
from .models import Message, MessageAttempt, MessagingSettings, WhatsAppReceipt, WhatsAppReply

K, S, R = Message.Kind, Message.Status, Message.Reason
LATE = timedelta(days=2)  # a check-up, payment or after-treatment message still goes up to 2 days late, never older
GRACE = timedelta(minutes=10)  # a reminder whose time passed more than this before it was planned is not sent
STUCK = timedelta(minutes=10)  # "sending" for longer than this: the worker stopped
RECEIPT_KEEP = timedelta(days=2)  # a receipt whose message is still not known by then is not one of ours
REVIVE = {R.OFF, R.CONSENT, R.CANCELLED, R.MOVED, R.OVER, R.DUPLICATE, R.PAID, R.CLOSED, R.GONE, R.ARCHIVED}
# Not in the SMS alphabet: one of them cuts an SMS from 160 to 70 letters, so it costs three (owner, 2026-12-16)
SMS_LETTERS = str.maketrans({"ë": "e", "Ë": "E", "ç": "c", "Ç": "C", "È": "E'"})
APPOINTMENT_KINDS = (K.CONFIRM, K.REMINDER, K.CANCEL)

TEXTS = {
    K.WAIT: _("Hello %(name)s, %(clinic)s has a free slot on %(date)s at %(time)s. Call %(phone)s by %(deadline)s. Booking requires confirmation."),
    K.CONFIRM: _("Hello %(name)s, your appointment at %(clinic)s is on %(date)s at %(time)s. To change it, contact us "
                 "at %(phone)s."),
    K.REMINDER: _("Hello %(name)s, a reminder of your appointment at %(clinic)s on %(date)s at %(time)s. To change "
                  "it, contact us at %(phone)s."),
    K.CANCEL: _("Hello %(name)s, your appointment at %(clinic)s on %(date)s at %(time)s is cancelled. To book "
                "another time, contact us at %(phone)s."),
    K.AFTERCARE: _("Hello %(name)s, thank you for your visit to %(clinic)s. If anything troubles you after the "
                   "treatment, contact us at %(phone)s."),
    K.CHECKUP: _("Hello %(name)s, this is %(clinic)s. It is time for your check-up: write or call us to book an "
                 "appointment. Thank you!"),
    K.PAYMENT: _("Hello %(name)s, this is %(clinic)s. A reminder that %(amount)s is still to pay. Thank you!"),
}


# ---------- who, where, in which language ----------

def address(person, channel):
    if channel == "email":
        return person.email
    digits = "".join(ch for ch in person.phone if ch.isdigit())
    return f"+{digits}" if len(digits) >= 8 else ""


def number_key(phone, config):
    return hmac.new(config.clinic_key.encode(), phone.encode(), hashlib.sha256).hexdigest()


def stopped(phone, config):
    return WhatsAppReply.objects.filter(blocked_number=number_key(phone, config)).exists()


def shared(phone, person):
    """Another file has this number too (a family phone): who wrote from it is not certain."""
    from apps.people.services import find_duplicates

    return find_duplicates(phone, "", person.pk).exists()


def channels(person, config):
    """The channels a message to this person may use, the preferred first: switched on here, agreed to by the patient
    (unticking stops what is still waiting) and with an address."""
    order = [person.message_channel] + [c for c in Message.Channel.values if c != person.message_channel]
    return [c for c in order if getattr(person, f"consent_{c}", False) and address(person, c)
            and providers.provider_for(c, config)
            and (c != "whatsapp" or not stopped(address(person, c), config))]


def language(person):
    return person.message_language or (person.preferred_language if person.international else "sq")


def _local(config, moment):
    return moment.astimezone(ZoneInfo(config.time_zone))


def _at(config, day, clock):
    return datetime.combine(day, clock, tzinfo=ZoneInfo(config.time_zone))


def in_hours(config, now):
    return config.send_from <= _local(config, now).time() < config.send_until


def _reachable(person, config):
    return person is not None and not person.is_archived and bool(channels(person, config))


# ---------- what should go: one set of rows per source ----------

def _stamp(appointment):
    return int(appointment.starts_at.timestamp())


def _first_that_day(appointment, config):
    """One reminder a day per patient: only their first planned appointment that day gets one."""
    day = _local(config, appointment.starts_at).date()
    start, end = _at(config, day, datetime.min.time()), _at(config, day + timedelta(days=1), datetime.min.time())
    return not Appointment.objects.filter(
        visit__person_id=appointment.visit.person_id, status=Appointment.Status.PLANNED, starts_at__gte=start,
        starts_at__lt=end, visit__archived_at__isnull=True).filter(
        Q(starts_at__lt=appointment.starts_at) | Q(starts_at=appointment.starts_at, pk__lt=appointment.pk)).exists()


def appointment_rows(appointment, config, now):
    visit = appointment.visit
    person = visit.person
    if not config.active or visit.is_archived or not _reachable(person, config) or now >= appointment.starts_at:
        return {}
    base, stamp = {"person": person, "appointment": appointment, "expires_at": appointment.starts_at}, _stamp(appointment)
    out = {}
    if appointment.status == Appointment.Status.PLANNED:
        if config.confirm:
            out[f"a{appointment.pk}:{stamp}:confirm"] = {**base, "kind": K.CONFIRM, "due_at": appointment.updated_at}
        if _first_that_day(appointment, config):
            for hours in {config.reminder_hours, config.reminder2_hours} - {0}:
                out[f"a{appointment.pk}:{stamp}:r{hours}"] = {
                    **base, "kind": K.REMINDER, "due_at": appointment.starts_at - timedelta(hours=hours)}
    elif appointment.status == Appointment.Status.CANCELLED and config.cancel_notice and Message.objects.filter(
            appointment=appointment, key__startswith=f"a{appointment.pk}:{stamp}:",
            status__in=[S.SENT, S.DELIVERED, S.UNKNOWN]).exists():  # only a patient who was told about it
        out[f"a{appointment.pk}:{stamp}:cancel"] = {**base, "kind": K.CANCEL, "due_at": appointment.updated_at}
    return out


def visit_rows(visit, config, now):
    if (not config.active or not config.aftercare_days or visit.status != Visit.Status.DONE or not visit.done_at
            or visit.is_archived or not _reachable(visit.person, config)):
        return {}
    due = visit.done_at + timedelta(days=config.aftercare_days)
    if now >= due + LATE:
        return {}
    return {f"v{visit.pk}:aftercare": {"person": visit.person, "visit": visit, "kind": K.AFTERCARE, "due_at": due,
                                       "expires_at": due + LATE}}


def debt(follow_up):
    """(amount, currency) still to pay on a "pays the rest by" reminder's visit: only a finished, priced visit; never
    more than the patient owes in that currency after their unused credit (planned treatment is not owed)."""
    from apps.finance import ledger
    from apps.finance.services import ZERO, visit_money

    visit = Visit.objects.filter(pk=follow_up.rule_key.rsplit(":", 1)[-1]).first()
    if visit is None or visit.status != Visit.Status.DONE:
        return ZERO, ""
    left = visit_money(visit)["remaining"] or ZERO
    return min(left, ledger.owed(visit.person).get(visit.amount_currency, ZERO)), visit.amount_currency


def follow_up_rows(follow_up, config, now):
    if not config.active or follow_up.status != FollowUp.Status.OPEN or follow_up.is_archived:
        return {}
    payment = follow_up.rule_key.startswith("klinika-pay:")
    if not (config.payments if payment else config.checkups) or not _reachable(follow_up.person, config):
        return {}
    due = _at(config, follow_up.due_on, config.send_from)
    if now >= due + LATE or (payment and not debt(follow_up)[0]):
        return {}
    kind = K.PAYMENT if payment else K.CHECKUP
    return {f"f{follow_up.pk}:{kind}": {"person": follow_up.person, "follow_up": follow_up, "kind": kind, "due_at": due,
                                        "expires_at": due + LATE}}


def checkup_rows(person, config, now):
    """Recurring check-up: N months after the patient's last finished visit, unless they have a planned appointment
    or Klinika already set a check-up for that visit."""
    from .services import months_later

    if not config.active or not config.checkup_months or not _reachable(person, config):
        return {}
    last = Visit.objects.filter(person=person, status=Visit.Status.DONE).exclude(date=None).order_by("-date", "-pk").first()
    if last is None or FollowUp.all_objects.filter(rule_key=f"klinika:{last.pk}").exists() or Appointment.objects.filter(
            visit__person=person, status=Appointment.Status.PLANNED, starts_at__gt=now).exists():
        return {}
    due = _at(config, months_later(last.date, config.checkup_months), config.send_from)
    if not due - timedelta(days=1) <= now < due + LATE:
        return {}
    return {f"p{person.pk}:checkup:{last.pk}": {"person": person, "visit": last, "kind": K.CHECKUP, "due_at": due,
                                                "expires_at": due + LATE}}


def rows_for(message, config, now):
    """What the message's own source wants now (to check one message again just before it goes)."""
    if message.kind == K.WAIT:
        from .waitlist import message_rows
        return message_rows(message, config, now)
    if message.kind in APPOINTMENT_KINDS:
        return appointment_rows(message.appointment, config, now) if message.appointment else {}
    if message.follow_up_id:
        return follow_up_rows(message.follow_up, config, now)
    if message.kind == K.AFTERCARE and message.visit:
        return visit_rows(message.visit, config, now)
    if message.kind == K.CHECKUP:
        return checkup_rows(message.person, config, now)
    return {}


def reason(message, config, now):
    """Why a message no longer goes (None: it still does)."""
    if message.key in rows_for(message, config, now):
        return None
    a = message.appointment
    if not config.active:
        return R.OFF
    if message.person.is_archived:
        return R.ARCHIVED
    if now >= message.expires_at:
        return R.LATE
    if not channels(message.person, config):
        return R.CONSENT
    if message.kind in APPOINTMENT_KINDS:
        if a is None:
            return R.GONE
        if f":{_stamp(a)}:" not in message.key:
            return R.MOVED
        if message.kind == K.CANCEL:
            return R.OFF if not config.cancel_notice else R.GONE
        if (message.kind == K.CONFIRM and not config.confirm) or (message.kind == K.REMINDER and int(
                message.key.rsplit(":r", 1)[-1]) not in {config.reminder_hours, config.reminder2_hours} - {0}):
            return R.OFF
        if a.status == Appointment.Status.CANCELLED:
            return R.CANCELLED
        return R.OVER if a.status != Appointment.Status.PLANNED else R.DUPLICATE
    if message.kind == K.PAYMENT:
        if not config.payments:
            return R.OFF
        return R.CLOSED if not message.follow_up or message.follow_up.status != FollowUp.Status.OPEN else R.PAID
    if message.kind == K.CHECKUP:
        if not (config.checkups if message.follow_up_id else config.checkup_months):
            return R.OFF
        return R.CLOSED if message.follow_up_id else R.GONE
    return R.OFF if message.kind == K.AFTERCARE and not config.aftercare_days else R.GONE


# ---------- 2. plan ----------

def plan(now=None):
    """Create the rows that should exist, bring back cancelled ones wanted again, cancel waiting ones no longer
    wanted. Safe to run twice and from two workers at once (one row per key). Returns (created, cancelled)."""
    config, now = MessagingSettings.get(), now or timezone.now()
    wanted = {}
    if config.active:
        from .waitlist import plan as wait_plan
        with recorder.system():
            wanted.update(wait_plan(config, now))
        # shortcut: every future appointment is looked at each run (a few queries each); fine for one clinic's
        # hundreds, add a horizon (the longest reminder) if a copy reaches thousands of future appointments
        for a in (Appointment.objects.filter(starts_at__gt=now, status__in=[Appointment.Status.PLANNED,
                                                                            Appointment.Status.CANCELLED])
                  .select_related("visit__person").order_by("starts_at", "pk")):
            wanted.update(appointment_rows(a, config, now))
        for v in Visit.objects.filter(status=Visit.Status.DONE, done_at__gte=now - timedelta(days=config.aftercare_days)
                                      - LATE).select_related("person") if config.aftercare_days else ():
            wanted.update(visit_rows(v, config, now))
        today = _local(config, now).date()
        for f in FollowUp.objects.filter(rule_key__startswith="klinika", status=FollowUp.Status.OPEN,
                                         due_on__gte=today - LATE, due_on__lte=today + timedelta(days=1)
                                         ).select_related("person"):
            wanted.update(follow_up_rows(f, config, now))
        if config.checkup_months:
            back = today - timedelta(days=31 * config.checkup_months + LATE.days + 1)
            for person in Person.objects.filter(visits__status=Visit.Status.DONE, visits__date__gte=back,
                                                visits__date__lte=today - timedelta(days=28 * config.checkup_months)
                                                ).distinct():
                wanted.update(checkup_rows(person, config, now))
    created = cancelled = 0
    with recorder.system():  # the CRM's own work stays out of the history
        existing = {m.key: m for m in Message.objects.filter(key__in=list(wanted))}
        for key, row in wanted.items():
            message = existing.get(key)
            if message is None:
                if row["kind"] == K.REMINDER and row["due_at"] < now - GRACE:
                    continue  # booked after its reminder time: the confirmation told them
                created += Message.objects.get_or_create(key=key, defaults=row)[1]
            elif message.status == S.CANCELLED and message.reason in REVIVE and not message.attempts.exists():
                _change(message.pk, S.CANCELLED, status=S.PENDING, reason="")
        for message in Message.objects.filter(status=S.PENDING).exclude(key__in=list(wanted)).select_related(
                "person", "appointment__visit__person", "follow_up__person", "visit__person"):
            cancelled += _cancel(message, reason(message, config, now) or R.GONE)
    return created, cancelled


@transaction.atomic
def _change(pk, expected, **fields):
    """Change a message only if it is still in the expected status (under its row lock): a worker's claim and the
    planner never overwrite each other."""
    message = Message.objects.select_for_update().filter(pk=pk, status=expected).first()
    if message is None:
        return False
    for name, value in fields.items():
        setattr(message, name, value)
    message.save()
    return True


def _cancel(message, why):
    late_after_tries = why == R.LATE and message.attempts.exists()
    return _change(message.pk, S.PENDING, status=S.FAILED if late_after_tries else S.CANCELLED, reason=why)


# ---------- 3. send ----------

def _failed_channels(message):
    attempts = message.attempts.filter(result="failed")
    if message.retried_at:
        attempts = attempts.filter(at__gt=message.retried_at)
    return set(attempts.values_list("channel", flat=True))


def _values(message, config):
    """The text's values and the WhatsApp template's parameters, in the message's language."""
    clinic = ClinicSettings.get()
    person = message.person
    values = {"name": person.first_name or person.display_name, "clinic": clinic.name,
              "phone": clinic.phone or clinic.email or clinic.name}
    if message.kind == K.WAIT:
        from .models import WaitOffer
        start = _local(config, WaitOffer.objects.get(pk=int(message.key.split(":")[1])).start)
        values.update(date=f"{start:%d.%m.%Y}", time=f"{start:%H:%M}",
                      deadline=f"{_local(config, message.expires_at):%H:%M}")
        params = [values[k] for k in ("name", "clinic", "date", "time", "phone", "deadline")]
    elif message.kind in APPOINTMENT_KINDS:
        start = _local(config, message.appointment.starts_at)
        values.update(date=f"{start:%d.%m.%Y}", time=f"{start:%H:%M}")
        params = [values[k] for k in ("name", "clinic", "date", "time", "phone")]
    elif message.kind == K.PAYMENT:
        amount, currency = debt(message.follow_up)
        values["amount"] = format_money(amount, currency, message.language)
        params = [values[k] for k in ("name", "clinic", "amount")]
    else:
        params = [values[k] for k in ("name", "clinic", "phone")] if message.kind == K.AFTERCARE else [
            values["name"], values["clinic"]]
    return values, params


@transaction.atomic
def _claim(config, now):
    """Take the next due message for this worker alone; None when there is none, False when it was cancelled at the
    last check. The message is "sending" before the provider is called, so a worker that dies leaves it unknown."""
    message = (Message.objects.select_for_update(skip_locked=True, of=("self",))
               .filter(status=S.PENDING, due_at__lte=now).filter(Q(next_try_at=None) | Q(next_try_at__lte=now))
               .select_related("person", "appointment__visit__person", "follow_up__person", "visit__person")
               .order_by("due_at", "pk").first())
    if message is None:
        return None
    why = reason(message, config, now)
    usable = [c for c in channels(message.person, config) if c not in _failed_channels(message)]
    if why or not usable:
        message.status = S.FAILED if (not why or (why == R.LATE and message.attempts.exists())) else S.CANCELLED
        message.reason = why or ""
        message.save()
        return False
    if message.channel not in usable:
        message.channel, message.tries = usable[0], 0
    message.language, message.to = language(message.person), address(message.person, message.channel)
    with translation.override(message.language):
        values, message.params = _values(message, config)
        message.text = str(TEXTS[message.kind]) % values
        if message.channel == "sms":
            message.text = message.text.translate(SMS_LETTERS)
        message.subject = f"{Message.Kind(message.kind).label} · {values['clinic']}"
    message.status, message.tries, message.next_try_at = S.SENDING, message.tries + 1, None
    message.save()
    return message


def _deliver(config, message, now):
    if message.kind == K.WAIT and not rows_for(message, config, now):
        _change(message.pk, S.SENDING, status=S.CANCELLED, reason=R.GONE)
        return
    if message.channel == "whatsapp" and stopped(message.to, config):
        _change(message.pk, S.SENDING, status=S.CANCELLED, reason=R.CONSENT)
        return
    provider = providers.provider_for(message.channel, config) or "test"
    key = f"{config.clinic_key}:{message.key}"  # one clinic's keys never meet another's at a shared provider
    try:
        provider_id = providers.send(provider, message, key, params=message.params, subject=message.subject)
    except providers.Retry as exc:
        result, provider_id, error = "retry", "", str(exc)
    except providers.Failed as exc:
        result, provider_id, error = "failed", "", str(exc)
    except Exception as exc:  # noqa: BLE001 — Unknown, or anything unexpected once the provider was called
        result, provider_id, error = "unknown", "", str(exc) or exc.__class__.__name__
    else:
        result, error = "sent", ""
    MessageAttempt.objects.create(message=message, channel=message.channel, provider=provider, result=result,
                                  provider_id=provider_id or "", error=error[:300])
    fields = {"error": error[:300]}
    if result != "retry":  # nothing left: an earlier try's ID stays, its late receipt still stops the next one
        fields["provider_id"] = provider_id or ""
    if result == "sent":
        fields.update(status=S.SENT, sent_at=now)
    elif result == "unknown":
        fields.update(status=S.UNKNOWN)
    elif result == "retry" and message.tries < config.max_tries:
        fields.update(status=S.PENDING, next_try_at=now + timedelta(minutes=config.retry_minutes * 2 ** (message.tries - 1)))
    else:  # surely not delivered on this channel (refused, or every try failed to reach the provider)
        if result == "retry":
            MessageAttempt.objects.create(message=message, channel=message.channel, provider=provider, result="failed",
                                          error="no answer after every try")
        left = [c for c in channels(message.person, config) if c not in _failed_channels(message)]
        if config.fallback and left:
            fields.update(status=S.PENDING, channel=left[0], tries=0)
        else:
            fields.update(status=S.FAILED)
    _change(message.pk, S.SENDING, **fields)
    if provider_id:
        apply_receipts([provider_id])  # one that arrived before this ID was stored
    return result


def apply_receipts(refs=None):
    """Apply the stored Meta receipts whose current send is known, each once. The webhook commits a receipt, and a
    send commits its ID, before calling this, so whichever comes last finds the other. It never queues another send,
    and proof of delivery wins over "failed" in any order."""
    config = MessagingSettings.get()
    attempt = MessageAttempt.objects.filter(message=OuterRef("pk"), provider="meta", channel="whatsapp",
                                            provider_id=OuterRef("provider_id"), result="sent")
    ours = Message.objects.filter(Exists(attempt)).filter(
        Q(channel="whatsapp") | Q(status=S.PENDING, retried_at__isnull=False))
    known = ours.values("provider_id") if refs is None else refs
    for receipt in WhatsAppReceipt.objects.filter(provider_id__in=known).order_by("pk"):
        with transaction.atomic():
            rows = [m for m in ours.select_for_update(of=("self",)).filter(provider_id=receipt.provider_id)
                    if number_key(m.to, config) == receipt.recipient]
            if len(rows) != 1:
                continue
            message = rows[0]
            if receipt.delivered and message.status == S.PENDING and message.retried_at:
                # Staff queued another attempt, but the original has now arrived. The sender uses the same row lock.
                message.status, message.channel, message.next_try_at = S.DELIVERED, "whatsapp", None
                message.save(update_fields=["status", "channel", "next_try_at", "updated_at"])
            elif message.status == S.SENT or (receipt.delivered and message.status == S.FAILED):
                message.status = S.DELIVERED if receipt.delivered else S.FAILED
                message.save(update_fields=["status", "updated_at"])  # the attempt stays as the provider answered
            receipt.delete()


def send_due(now=None, limit=200):
    """Send what is due, inside the sending hours. Two workers at once never take the same message. Returns how
    many were handed to a provider. A slow provider can make a run long, so the clock and the settings are read again
    for each message."""
    handed = 0
    with recorder.system():
        for _ in range(limit):
            config, moment = MessagingSettings.get(), now or timezone.now()
            if not config.active or not in_hours(config, moment) or subscription.state()[0] == "paused":
                break
            message = _claim(config, moment)
            if message is None:
                break
            if message:
                if subscription.state()[0] == "paused":
                    _change(message.pk, S.SENDING, status=S.PENDING, tries=max(0, message.tries - 1))
                    break
                if _deliver(config, message, moment) is not None:
                    handed += 1
    return handed


# ---------- 1. recover, and the job ----------

def recover(now=None):
    """A message "sending" for too long: its worker stopped after calling the provider, or before. It may have gone,
    so it is never sent again by itself: result unknown, for staff to check. Unless this try was already recorded as
    accepted: then it is, with its ID, and its receipt can still be applied."""
    now, count = now or timezone.now(), 0
    with recorder.system():
        for message in Message.objects.filter(status=S.SENDING, updated_at__lt=now - STUCK):
            accepted = message.attempts.filter(result="sent", at__gte=message.updated_at).last()
            fields = ({"status": S.SENT, "provider_id": accepted.provider_id, "sent_at": accepted.at} if accepted
                      else {"status": S.UNKNOWN, "reason": R.STOPPED})
            count += _change(message.pk, S.SENDING, **fields)
        apply_receipts()  # a process stopped between storing and applying
        WhatsAppReceipt.objects.filter(received_at__lt=now - RECEIPT_KEEP).delete()
    return count


def run(now=None):
    """The 5-minute job: recover, plan, send."""
    if subscription.state()[0] == "paused":
        return 0
    recover(now)
    plan(now)
    return send_due(now)


# ---------- staff (Klinika → Messages) ----------

def try_again(message):
    """Failed, or result unknown and staff checked it did not arrive: one more round on the agreed channels. Accepted
    and then reported as failed (e.g. the number is not on WhatsApp): another agreed channel first, if there is one."""
    config, last, channel = MessagingSettings.get(), message.attempts.last(), message.channel
    if message.status == S.FAILED and config.fallback and last and last.result == "sent":
        channel = next((c for c in channels(message.person, config) if c != channel), channel)
    return _change(message.pk, message.status if message.status in (S.FAILED, S.UNKNOWN) else None,
                   status=S.PENDING, channel=channel, tries=0, next_try_at=None, reason="", retried_at=timezone.now(),
                   due_at=min(message.due_at, timezone.now()))


def mark_arrived(message):
    """Result unknown, and staff saw it arrived."""
    return _change(message.pk, S.UNKNOWN, status=S.DELIVERED, reason="")


def cancel_by_staff(message):
    return _change(message.pk, S.PENDING, status=S.CANCELLED, reason=R.STAFF)


def overview(messages):
    """Counts for the page: waiting, sent, problems (failed or unknown), cancelled."""
    groups = {"upcoming": [S.PENDING, S.SENDING], "sent": [S.SENT, S.DELIVERED], "problems": [S.FAILED, S.UNKNOWN],
              "cancelled": [S.CANCELLED]}
    return {name: messages.filter(status__in=statuses).count() for name, statuses in groups.items()}, groups
