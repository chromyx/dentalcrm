import hashlib
import hmac
import json
from datetime import timedelta

import pytest
from django.urls import reverse

from apps.clinic import messaging
from apps.clinic.models import WhatsAppReceipt, WhatsAppReply, WhatsAppSettings
from .test_n1_messages import NOW, book, clean_provider, config, patient, sent  # noqa: F401

pytestmark = pytest.mark.django_db


@pytest.fixture
def url(settings):
    settings.WHATSAPP_APP_SECRET = "synthetic"
    settings.WHATSAPP_VERIFY_TOKEN = "challenge-token"
    WhatsAppSettings.objects.create(pk=1, phone_number_id="123")
    return reverse("clinic:whatsapp_webhook")


@pytest.fixture
def original(config):
    book(patient(), NOW + timedelta(days=2))
    messaging.run(NOW)
    return sent("confirm")[0]


def post(client, url, *events, number="123", secret=b"synthetic", statuses=()):
    value = {"metadata": {"phone_number_id": number}, "messages": events, "statuses": statuses}
    body = json.dumps({"object": "whatsapp_business_account", "entry": [
        {"changes": [{"field": "messages", "value": value}]}]}).encode()
    sig = hmac.new(secret, body, hashlib.sha256).hexdigest()
    return client.post(url, body, content_type="application/json", HTTP_X_HUB_SIGNATURE_256="sha256=" + sig)


def event(m, **changes):
    return {"from": m.to[1:], "context": {"id": m.provider_id}, "id": "in-1",
            "type": "text", "text": {"body": "Po"}, **changes}


def receipt(m, status, **changes):
    return {"id": m.provider_id, "recipient_id": m.to[1:], "status": status, **changes}


def test_delivery_statuses_are_signed_scoped_and_idempotent(client, url, original):
    delivered = receipt(original, "delivered")
    # A callback cannot make a test-provider attempt look like a real delivery.
    assert post(client, url, statuses=[delivered]).status_code == 200
    original.refresh_from_db()
    assert original.status == "sent"
    WhatsAppReceipt.objects.all().delete()  # kept for a send not known yet; below the same attempt becomes Meta's
    original.attempts.update(provider="meta")

    assert post(client, url, secret=b"wrong", statuses=[delivered]).status_code == 403
    assert post(client, url, number="999", statuses=[delivered]).status_code == 200
    post(client, url, statuses=[receipt(original, "delivered", recipient_id="355690000000"),
                                receipt(original, "delivered", id="other"), receipt(original, ["delivered"]),
                                receipt(original, "sent")])
    original.refresh_from_db()
    assert original.status == "sent"

    for _ in range(2):
        assert post(client, url, statuses=[receipt(original, "read"), delivered]).status_code == 200
    post(client, url, statuses=[receipt(original, "failed"), receipt(original, "sent")])
    original.refresh_from_db()
    assert original.status == "delivered"
    assert original.attempts.count() == 1
    assert not WhatsAppReply.objects.exists()


def test_failed_receipt_stops_at_failed_and_old_receipts_cannot_change_a_retry(client, url, original):
    original.attempts.update(provider="meta")
    failed = receipt(original, "failed")
    for _ in range(2):
        assert post(client, url, statuses=[failed]).status_code == 200
    original.refresh_from_db()
    assert original.status == "failed"
    assert messaging.send_due(NOW + timedelta(minutes=5)) == 0
    post(client, url, statuses=[receipt(original, "delivered")])
    original.refresh_from_db()
    assert original.status == "delivered"  # positive delivery proof can arrive late

    original.status = "pending"
    original.save(update_fields=["status"])
    post(client, url, statuses=[receipt(original, "delivered")])
    original.refresh_from_db()
    assert original.status == "pending"
    original.status, original.provider_id = "sent", "current-provider-id"
    original.save(update_fields=["status", "provider_id"])
    post(client, url, statuses=[failed])
    original.refresh_from_db()
    assert original.status == "sent"


def test_a_restarted_worker_never_repeats_a_simulated_id(client, url, original):
    """The rehearsal of 2026-12-15: after a restart the counter began again at test-1, so a reply matched two
    messages and the reschedule request was lost."""
    from apps.clinic import providers

    providers.TEST_SENT.clear()  # what a restart does
    book(patient("Besa", phone="+355691110009"), NOW + timedelta(days=3))
    messaging.run(NOW)
    assert len({m.provider_id for m in sent("confirm")}) == 2
    post(client, url, event(original, text={"body": "reschedule"}))
    assert WhatsAppReply.objects.get().intent == "reschedule"


def test_access(client, url, settings):
    params = {"hub.mode": "subscribe", "hub.verify_token": "challenge-token", "hub.challenge": "456"}
    assert client.get(url, params).content == b"456"
    assert client.get(url, {**params, "hub.verify_token": "bad"}).status_code == 403
    assert post(client, url, secret=b"wrong").status_code == 403
    settings.KARTELA_OPERATOR = True
    assert post(client, url).status_code == 404
    settings.KARTELA_OPERATOR = False
    settings.WHATSAPP_APP_SECRET = ""
    assert post(client, url).status_code == 404


def test_a_stop_still_arrives_while_the_copy_is_paused(client, url, original, config):
    from datetime import date

    from apps.core import control
    from apps.core.subscription import status

    control.set_paid_until(date(2020, 1, 1))
    assert status()[0] == "paused"
    assert post(client, url, event(original, text={"body": "STOP"})).status_code == 200
    assert "whatsapp" not in messaging.channels(original.person, config)
    assert client.get(reverse("clinic:replies")).status_code == 302  # everything else stays closed


def test_batch_and_replay(client, url, original):
    a = original.appointment
    start = a.starts_at
    events = [event(original), event(original, id="in-2", type="button", button={"payload": "reschedule"}),
              event(original, id="in-3", type="interactive", interactive={"button_reply": {"id": "confirm"}})]
    assert post(client, url, *events, number="999").status_code == 200
    assert not WhatsAppReply.objects.exists()
    for _ in range(2):
        assert post(client, url, *events).status_code == 200
    assert list(original.replies.order_by("pk").values_list("intent", flat=True)) == ["confirm", "reschedule", "confirm"]
    a.refresh_from_db()
    assert a.starts_at == start and a.status == a.Status.PLANNED


@pytest.mark.parametrize("case", ["moved", "cancelled", "sender", "context", "consent", "ambiguous", "expired"])
def test_uncertain_replies(client, url, original, case):
    a = original.appointment
    data = event(original)
    if case == "moved":
        a.starts_at += timedelta(hours=1)
        a.save()
    elif case == "cancelled":
        a.status = a.Status.CANCELLED
        a.save()
    elif case == "sender":
        data["from"] = "355691110001"
    elif case == "context":
        del data["context"]
    elif case == "consent":
        original.person.consent_whatsapp = False
        original.person.save()
    elif case == "expired":
        a.starts_at = NOW - timedelta(days=3)
        a.save()
    else:
        data["text"]["body"] = "Po, por më vonë"
    assert post(client, url, data).status_code == 200
    row = WhatsAppReply.objects.get()
    assert row.intent == "review"
    assert row.original_id == (original.pk if case == "ambiguous" else None)


def test_conflict_review_and_privacy(client, django_user_model, url, original):
    staff = django_user_model.objects.create_user("reception")
    client.force_login(staff)
    inbox = reverse("clinic:replies")
    a = original.appointment
    start = a.starts_at
    post(client, url, event(original), event(original, id="change", text={"body": "Ndrysho orarin"}))
    assert client.get(inbox).content.count(b"Conflicting replies") == 2
    reply = original.replies.get(intent="confirm")
    path = reverse("clinic:review_reply", args=[reply.pk])
    assert client.get(path).status_code == 405
    assert client.post(path).status_code == 302
    reply.refresh_from_db()
    first = reply.reviewed_at
    assert first and reply.reviewed_by == staff
    client.post(path)
    reply.refresh_from_db()
    assert reply.reviewed_at == first
    assert b"Patient replied yes" in client.get(inbox + "?show=reviewed").content
    a.refresh_from_db()
    assert a.starts_at == start and a.status == a.Status.PLANNED
    a.starts_at += timedelta(hours=2)
    a.save()
    assert b"Original booking has changed" in client.get(inbox).content
    original.person.owner_only = True
    original.person.save()
    assert b"Time change requested" not in client.get(inbox).content
    assert client.post(path).status_code == 404
    replies_tab = " ".join(client.get(reverse("clinic:messages")).content.decode().split())
    assert "WhatsApp replies</a>" in replies_tab  # the desk tab shows no count: nothing this login may see waits


def test_stop_without_context_is_private_and_blocks_number(client, django_user_model, original, url, config):
    from apps.clinic import providers

    shared = patient(first="Other")
    assert "whatsapp" in messaging.channels(shared, config)
    data = event(original, context={}, text={"body": " STOP "})
    for _ in range(2):
        assert post(client, url, data).status_code == 200
    reply = WhatsAppReply.objects.get()
    assert reply.blocked_number and original.to not in reply.sender_encrypted
    assert "whatsapp" not in messaging.channels(shared, config)
    assert "whatsapp" not in messaging.channels(original.person, config)
    original.status = "sending"
    original.save()
    count = len(providers.TEST_SENT)
    assert messaging._deliver(config, original, NOW) is None
    assert len(providers.TEST_SENT) == count
    original.refresh_from_db()
    assert original.status == "cancelled"
    inbox = reverse("clinic:replies")
    path = reverse("clinic:review_reply", args=[reply.pk])
    client.force_login(django_user_model.objects.create_user("desk"))
    assert original.to.encode() not in client.get(inbox).content
    assert client.post(path).status_code == 404
    client.force_login(django_user_model.objects.create_superuser("owner", password="synthetic-only"))
    assert original.to.encode() in client.get(inbox).content
    assert client.post(path).status_code == 302
    reply.refresh_from_db()
    assert not reply.sender_encrypted
    assert "whatsapp" not in messaging.channels(shared, config)
