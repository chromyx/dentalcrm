"""ID1. Signed WhatsApp appointment replies. No slot changes or outbound messages."""
import hashlib
import hmac
import json
import re

from django.conf import settings
from django.contrib.auth.decorators import login_not_required
from django.db import transaction
from django.http import HttpResponse

from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods

from apps.audit import recorder
from apps.core import secrets as crypto
from .reception import enqueue
from .messaging import address, apply_receipts, number_key
from .models import Message, MessagingSettings, WhatsAppReceipt, WhatsAppReply, WhatsAppSettings


def obj(value):
    return value if isinstance(value, dict) else {}


def items(value):
    return (v for v in value if isinstance(v, dict)) if isinstance(value, list) else ()


def delivery_receipt(event, config):
    """The receipt to keep, or None. Read also proves delivery."""
    ref, recipient, status = event.get("id"), event.get("recipient_id"), event.get("status")
    if (not isinstance(ref, str) or not ref or len(ref) > 120 or "\x00" in ref
            or not isinstance(recipient, str) or not re.fullmatch("[0-9]{8,15}", recipient)
            or status not in ("delivered", "read", "failed")):
        return None
    return WhatsAppReceipt(provider_id=ref, recipient=number_key("+" + recipient, config), delivered=status != "failed")


def intent(event):
    kind = event.get("type")
    if kind == "text":
        choice = obj(event.get("text")).get("body")
    elif kind == "button":
        choice = obj(event.get("button")).get("payload")
    elif kind == "interactive":
        choice = obj(obj(event.get("interactive")).get("button_reply")).get("id")
    else:
        return "review"
    key = " ".join(choice.casefold().split()) if isinstance(choice, str) else ""
    if key in {"stop", "unsubscribe", "ndalo", "basta"}:
        return "stop"
    if key in {"confirm", "po", "yes", "sì", "si"}:
        return "confirm"
    if key in {"reschedule", "ndrysho orarin", "change time", "cambia orario"}:
        return "reschedule"
    return "review"


def match(event):
    from django.utils import timezone
    from apps.visits.models import Appointment

    ref = obj(event.get("context")).get("id")
    sender = event.get("from")
    if not isinstance(ref, str) or not ref or "\x00" in ref or len(ref) > 120:
        return None
    if not isinstance(sender, str) or not re.fullmatch("[0-9]{8,15}", sender):
        return None
    rows = list(Message.objects.select_related("appointment__visit", "person").filter(
        provider_id=ref, channel="whatsapp", status__in=["sent", "delivered"],
        kind__in=["confirm", "reminder"])[:2])
    if len(rows) != 1:
        return None
    msg = rows[0]
    a = msg.appointment
    if (not a or a.status != Appointment.Status.PLANNED or a.starts_at <= timezone.now()
            or a.starts_at != msg.expires_at or a.visit.is_archived or msg.person.is_archived
            or a.visit.person_id != msg.person_id or msg.to != "+" + sender
            or address(msg.person, "whatsapp") != msg.to or not msg.person.consent_whatsapp):
        return None
    return msg


def receive(payload, phone_id):
    if obj(payload).get("object") != "whatsapp_business_account":
        return
    changes = []
    for entry in items(payload.get("entry")):
        for change in items(entry.get("changes")):
            value = obj(change.get("value"))
            if change.get("field") == "messages" and obj(value.get("metadata")).get("phone_number_id") == phone_id:
                changes.append(value)
    config = MessagingSettings.get()
    receipts = [r for value in changes for event in items(value.get("statuses")) if (r := delivery_receipt(event, config))]
    if receipts:  # sorted: two batches at once take their rows in the same order
        receipts.sort(key=lambda r: (r.provider_id, r.recipient, r.delivered))
        WhatsAppReceipt.objects.bulk_create(receipts, ignore_conflicts=True)  # committed first: see apply_receipts
        apply_receipts([r.provider_id for r in receipts])
    receive_replies(changes, config)


@transaction.atomic
def receive_replies(changes, config):
    for value in changes:
        for event in items(value.get("messages")):
            uid = event.get("id")
            if not isinstance(uid, str) or not uid.strip() or len(uid) > 255 or "\x00" in uid:
                continue
            original = match(event)
            sender = event.get("from")
            phone = "+" + sender if isinstance(sender, str) and re.fullmatch("[0-9]{8,15}", sender) else ""
            choice = intent(event)
            blocked = number_key(phone, config) if choice == "stop" and phone else ""
            reply, created = WhatsAppReply.objects.get_or_create(provider_id=uid, defaults={
                "original": original, "intent": choice if original and not blocked else "review",
                "blocked_number": blocked,
                "sender_encrypted": crypto.encrypt(phone) if not original else "",
            })
            if created:
                enqueue(reply)


@csrf_exempt
@login_not_required
@require_http_methods(["GET", "POST"])
def webhook(request):
    secret = settings.WHATSAPP_APP_SECRET
    token = settings.WHATSAPP_VERIFY_TOKEN
    if not secret or not token or settings.KARTELA_OPERATOR:
        return HttpResponse(status=404)
    if request.method == "GET":
        query = request.GET
        if (query.get("hub.mode") == "subscribe"
                and hmac.compare_digest(query.get("hub.verify_token", "").encode(), token.encode())
                and query.get("hub.challenge")):
            return HttpResponse(query["hub.challenge"], content_type="text/plain")
        return HttpResponse(status=403)
    body = request.body
    signature = b"sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest().encode()
    if not hmac.compare_digest(signature, request.headers.get("X-Hub-Signature-256", "").encode()):
        return HttpResponse(status=403)
    try:
        payload = json.loads(body)
    except (ValueError, RecursionError):
        return HttpResponse(status=400)
    phone_id = WhatsAppSettings.objects.values_list("phone_number_id", flat=True).first()
    if not phone_id:
        return HttpResponse(status=503)
    with recorder.system():  # the history is what people did: the review is in it, the delivery is not
        receive(payload, phone_id)
    return HttpResponse(status=200)
