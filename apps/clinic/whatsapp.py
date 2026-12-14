"""Automatic Klinika reminders by WhatsApp (Meta's WhatsApp Cloud API, about $0.02 a message to Albania; the owner's
choice, 2026-12-10). Every morning the job sends each check-up / pay-the-rest reminder that falls due, once.

The messages are Meta-approved templates (Utility, Albanian) created by the owner in WhatsApp Manager; their texts are
in docs/PLAN_KLINIKA.md. Tests replace `meta.post`, so nothing here talks to Meta during tests.
"""

from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from apps.audit import recorder
from apps.core.models import ClinicSettings
from apps.marketing import meta
from apps.people.models import FollowUp

from . import services
from .models import WhatsAppMessage, WhatsAppSettings

LATE_DAYS = 2  # a reminder missed while the server was down still goes up to 2 days late, never older ones
MAX_TRIES = 3
SENDING = "sending"  # claimed before Meta is asked; left like this only if the run stopped mid-way: never sent again


def _claim(follow_up, phone, template):
    """Mark the reminder as being sent before Meta is asked (A7): a second run at the same moment waits on the lock,
    then sees the mark and skips it. Returns the WhatsAppMessage, or None when it is sent, being sent, or out of tries."""
    with transaction.atomic():
        FollowUp.objects.select_for_update().filter(pk=follow_up.pk).first()
        message = WhatsAppMessage.objects.filter(follow_up=follow_up).first() or WhatsAppMessage(follow_up=follow_up)
        if message.ok or message.error == SENDING or message.tries >= MAX_TRIES:
            return None
        message.phone, message.template, message.tries, message.error = phone, template, message.tries + 1, SENDING
        message.save()
        return message


def send_template(config, phone, template, params):
    """Send one approved template message; returns Meta's message ID or raises meta.MetaError."""
    payload = {
        "messaging_product": "whatsapp", "to": "".join(ch for ch in phone if ch.isdigit()), "type": "template",
        "template": {"name": template, "language": {"code": config.language},
                     "components": [{"type": "body", "parameters": [{"type": "text", "text": str(p)} for p in params]}]},
    }
    answer = meta.post(f"{config.phone_number_id}/messages", config.token, payload)
    return ((answer.get("messages") or [{}])[0]).get("id", "")


def reminder_message(follow_up, clinic_name):
    """(settings field of the template, its parameters) for a Klinika reminder, or None when there is nothing to say
    (the rest was paid in the meantime). Parameters: {{1}} first name, {{2}} clinic, {{3}} amount (payment only)."""
    name = follow_up.person.first_name or follow_up.person.display_name
    if follow_up.rule_key.startswith("klinika-pay:"):
        amount = services.still_to_pay(follow_up)
        return ("payment_template", [name, clinic_name, amount]) if amount else None
    return "checkup_template", [name, clinic_name]


def send_due_reminders():
    """Send today's Klinika reminders (and those up to LATE_DAYS late). Safe to run twice: a reminder sent once is
    never sent again; a failed one is tried again on the next run, at most MAX_TRIES times. Returns how many went."""
    config = WhatsAppSettings.get()
    if not config.ready:
        return 0
    clinic = ClinicSettings.get().name
    today = timezone.localdate()
    due = (FollowUp.objects.filter(rule_key__startswith="klinika", status=FollowUp.Status.OPEN,
                                   due_on__gte=today - timedelta(days=LATE_DAYS), due_on__lte=today)
           .exclude(person__phone="").exclude(whatsapp_message__ok=True).exclude(whatsapp_message__error=SENDING)
           .exclude(whatsapp_message__tries__gte=MAX_TRIES).select_related("person"))
    sent = 0
    with recorder.system():  # the CRM's own work stays out of the history
        for follow_up in due:
            what = reminder_message(follow_up, clinic)
            if what is None:
                continue
            field, params = what
            template, phone = getattr(config, field), follow_up.person.phone
            message = _claim(follow_up, phone, template)
            if message is None:
                continue
            try:
                message.message_id = send_template(config, phone, template, params)
            except meta.MetaError as exc:
                message.ok, message.error = False, str(exc)[:300]
                config.last_error, config.last_error_at = message.error, timezone.now()
                config.save(update_fields=["last_error", "last_error_at"])
            else:
                message.ok, message.error = True, ""
                sent += 1
            message.save()
    return sent
