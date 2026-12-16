"""ID5: Meta's signed receipt may arrive before the answer that carries the message's ID. `meta.post` is replaced by one
that calls the webhook while the send is still open; nothing leaves the test and every patient is fictional."""

import threading
from datetime import timedelta

import pytest
from django.core import mail
from django.db import connections
from django.test import Client
from django.urls import reverse

from apps.clinic import messaging, replies, whatsapp
from apps.clinic.models import Message, WhatsAppReceipt, WhatsAppSettings
from apps.marketing.meta import MetaError

from .test_id1_replies import post
from .test_n1_messages import book
from .test_whatsapp import NOW, checkup, config  # noqa: F401

pytestmark = pytest.mark.django_db
S = Message.Status
TO = "355691234567"


@pytest.fixture
def meta(monkeypatch, settings, config):
    """Meta, with a script per send: the receipts that arrive before its answer, then the ID (or the error)."""
    settings.MESSAGES_LIVE = True
    settings.WHATSAPP_APP_SECRET, settings.WHATSAPP_VERIFY_TOKEN = "synthetic", "challenge-token"
    script, calls = [], []

    def fake_post(path, token, payload):
        calls.append(payload["to"])
        early, answer = script.pop(0)
        for statuses in early:
            assert hook(*statuses).status_code == 200
        if isinstance(answer, Exception):
            raise answer
        return {"messages": [{"id": answer}]}

    monkeypatch.setattr(whatsapp.meta, "post", fake_post)
    fake_post.script, fake_post.calls = script, calls
    return fake_post


def hook(*statuses, **extra):
    return post(Client(), reverse("clinic:whatsapp_webhook"), statuses=statuses, **{"number": "123456", **extra})


def status(ref, state, recipient=TO):
    return {"id": ref, "recipient_id": recipient, "status": state}


@pytest.mark.parametrize(("early", "expected"), [
    (["delivered"], S.DELIVERED),
    (["read"], S.DELIVERED),
    (["failed"], S.FAILED),
    (["sent"], S.SENT),  # accepted only: never shown as delivered
    (["delivered", "delivered", "read"], S.DELIVERED),
    (["failed", "delivered"], S.DELIVERED),
    (["delivered", "failed"], S.DELIVERED),  # whatever the order, proof of delivery wins
])
def test_receipt_before_the_answer(meta, early, expected):
    meta.script.append(([[status("wamid.A", s)] for s in early], "wamid.A"))
    checkup(consent_email=True, email="besa@example.test")
    assert messaging.run(NOW) == 1
    message = Message.objects.get()
    assert (message.status, message.provider_id, message.sent_at) == (expected, "wamid.A", NOW)
    assert not WhatsAppReceipt.objects.exists()
    for s in early:  # Meta repeats its callbacks
        hook(status("wamid.A", s))
    assert messaging.run(NOW + timedelta(minutes=30)) == 0  # a receipt never starts another send, on any channel
    message.refresh_from_db()
    assert message.status == expected and message.attempts.get().result == "sent"
    assert len(meta.calls) == 1 and not mail.outbox


def test_early_receipts_of_others_are_never_applied(meta):
    early = [[status("wamid.A", "delivered", recipient="355690000000"), status("wamid.other", "delivered"),
              status("wamid.A", ["delivered"]), status(None, "delivered"), status("wamid.A", "delivered", recipient="x")]]
    meta.script.append((early, "wamid.A"))
    checkup()
    messaging.run(NOW)
    assert hook(status("wamid.A", "delivered"), number="999").status_code == 200  # another clinic's number
    assert hook(status("wamid.A", "delivered"), secret=b"wrong").status_code == 403
    assert Message.objects.get().status == S.SENT
    waiting = WhatsAppReceipt.objects
    assert sorted(waiting.values_list("provider_id", flat=True)) == ["wamid.A", "wamid.other"]
    assert not any(number in r.recipient for r in waiting.all() for number in (TO, "355690000000"))  # never the number itself
    messaging.recover(NOW)
    assert Message.objects.get().status == S.SENT and waiting.count() == 2
    messaging.recover(NOW + messaging.RECEIPT_KEEP)
    assert not waiting.exists()


def test_receipts_of_an_old_attempt_never_change_the_current_one(meta):
    meta.script.append(([[status("wamid.A", "failed")]], "wamid.A"))
    checkup()
    messaging.run(NOW)
    message = Message.objects.get()
    assert message.status == S.FAILED and messaging.run(NOW + timedelta(minutes=5)) == 0
    assert messaging.try_again(message)  # only staff start another try
    meta.script.append(([[status("wamid.A", "delivered")], [status("wamid.A", "failed")]], "wamid.B"))
    messaging.run(NOW + timedelta(minutes=10))
    hook(status("wamid.A", "delivered"))
    messaging.recover(NOW + timedelta(minutes=15))
    message.refresh_from_db()
    assert (message.status, message.provider_id) == (S.SENT, "wamid.B")
    hook(status("wamid.B", "read"))
    message.refresh_from_db()
    assert message.status == S.DELIVERED and len(meta.calls) == 2


def test_delivery_while_a_manual_fallback_is_queued_stops_the_duplicate(meta):
    meta.script.append(([[status("wamid.A", "failed")]], "wamid.A"))
    checkup(consent_email=True, email="demo@example.test")
    messaging.run(NOW)
    message = Message.objects.get()
    assert messaging.try_again(message)
    message.refresh_from_db()
    assert (message.status, message.channel) == (S.PENDING, "email")
    hook(status("wamid.A", "read"))
    assert messaging.run(NOW + timedelta(minutes=5)) == 0
    message.refresh_from_db()
    assert (message.status, message.channel) == (S.DELIVERED, "whatsapp")
    assert message.attempts.count() == 1 and not mail.outbox


def test_late_delivery_still_stops_a_retry_that_could_not_connect(meta):
    """The retry found Meta unreachable and waits again: the first try's ID is kept, so its proof still counts."""
    meta.script.extend([([[status("wamid.A", "failed")]], "wamid.A"), ([], MetaError("down", status="network"))])
    checkup()
    messaging.run(NOW)
    assert messaging.try_again(Message.objects.get())
    messaging.run(NOW + timedelta(minutes=5))
    assert Message.objects.get().status == S.PENDING
    hook(status("wamid.A", "delivered"))
    assert messaging.run(NOW + timedelta(minutes=60)) == 0
    assert Message.objects.get().status == S.DELIVERED and len(meta.calls) == 2


def test_a_receipt_never_settles_or_resends_a_lost_answer(meta):
    """No ID came back, so nothing proves the receipt is this message's: staff decide, as before."""
    meta.script.append(([[status("wamid.lost", "delivered")]], MetaError("lost", status="unknown")))
    checkup(consent_email=True, email="besa@example.test")
    messaging.run(NOW)
    hook(status("wamid.lost", "failed"))
    for minutes in (5, 20, 60):
        assert messaging.run(NOW + timedelta(minutes=minutes)) == 0
    message = Message.objects.get()
    assert (message.status, message.provider_id) == (S.UNKNOWN, "")
    assert len(meta.calls) == 1 and not mail.outbox


def test_a_stop_before_applying_is_finished_by_the_next_run(meta, monkeypatch):
    meta.script.append(([[status("wamid.A", "delivered")]], "wamid.A"))
    checkup()
    with monkeypatch.context() as m:
        m.setattr(messaging, "apply_receipts", lambda *refs: None)  # the worker stopped right after storing the ID
        m.setattr(replies, "apply_receipts", lambda *refs: None)
        messaging.run(NOW)
    assert Message.objects.get().status == S.SENT and WhatsAppReceipt.objects.count() == 1
    assert messaging.run(NOW + timedelta(minutes=5)) == 0
    assert Message.objects.get().status == S.DELIVERED and not WhatsAppReceipt.objects.exists()


@pytest.mark.parametrize(("consent", "fallback", "channel"), [
    (True, True, "email"), (False, True, "whatsapp"), (True, False, "whatsapp")])
def test_staff_try_again_after_a_reported_failure_uses_another_agreed_channel(meta, config, consent, fallback, channel):
    """WhatsApp reports "not on WhatsApp" only after accepting: trying it again there would fail the same way."""
    config.fallback = fallback
    config.save()
    meta.script.extend([([[status("wamid.A", "failed")]], "wamid.A"), ([], "wamid.B")])
    checkup(consent_email=consent, email="besa@example.test")
    messaging.run(NOW)
    assert messaging.run(NOW + timedelta(minutes=5)) == 0 and not mail.outbox  # only when staff ask
    assert messaging.try_again(Message.objects.get())
    messaging.run(NOW + timedelta(minutes=10))
    message = Message.objects.get()
    assert (message.status, message.channel) == (S.SENT, channel)
    assert len(mail.outbox) == (channel == "email") and len(meta.calls) == (1 if channel == "email" else 2)


def test_a_late_booking_gets_only_its_confirmation_and_a_night_receipt_sends_nothing(meta):
    meta.script.append(([[status("wamid.A", "delivered")]], "wamid.A"))
    person = checkup().person
    person.follow_ups.all().delete()
    book(person, NOW + timedelta(hours=23))  # after its 24-hour reminder time: the confirmation told them
    assert messaging.run(NOW) == 1
    message = Message.objects.get()
    assert (message.kind, message.status) == ("confirm", S.DELIVERED)
    hook(status("wamid.A", "failed"))
    assert messaging.run(NOW + timedelta(hours=12)) == 0  # 22:00
    assert Message.objects.get().status == S.DELIVERED and len(meta.calls) == 1


def test_a_stop_after_the_answer_keeps_its_id_and_receipt(meta, monkeypatch):
    """The worker died after recording the accepted try, before the message itself: known to be accepted, not unknown."""
    meta.script.append(([[status("wamid.A", "delivered")]], "wamid.A"))
    checkup()
    messaging.plan(NOW)
    with monkeypatch.context() as m:
        m.setattr(messaging, "_change", lambda *args, **fields: False)
        messaging.send_due(NOW)
    message = Message.objects.get()
    assert (message.status, message.provider_id) == (S.SENDING, "")
    messaging.run(NOW + timedelta(minutes=15))
    message.refresh_from_db()
    assert (message.status, message.provider_id) == (S.DELIVERED, "wamid.A") and message.sent_at
    assert len(meta.calls) == 1


@pytest.mark.parametrize("change", ["evening", "switched off"])
def test_a_long_run_stops_when_the_hours_end_or_it_is_switched_off(meta, monkeypatch, config, change):
    clock = [NOW]
    monkeypatch.setattr(messaging.timezone, "now", lambda: clock[0])

    def slow(path, token, payload):
        meta.calls.append(payload["to"])
        if change == "evening":
            clock[0] = NOW.replace(hour=20, minute=1)
        else:
            type(config).objects.update(active=False)
        return {"messages": [{"id": f"wamid.{len(meta.calls)}"}]}

    monkeypatch.setattr(whatsapp.meta, "post", slow)
    for n in range(3):
        checkup(phone=f"+35569444000{n}")
    assert messaging.run() == 1 and len(meta.calls) == 1
    assert Message.objects.filter(status=S.PENDING).count() == 2


@pytest.mark.django_db(transaction=True)
def test_receipt_and_answer_at_the_same_moment(meta, monkeypatch):
    """Meta calls twice from other connections exactly while the answer is stored: none is lost, without the sweep."""
    people, threads, codes = 12, [], []
    WhatsAppSettings.get()

    def callback(ref, to, barrier):
        try:
            barrier.wait()
            codes.append(hook(status(ref, "delivered", recipient=to)).status_code)
        finally:
            connections.close_all()

    def answer(path, token, payload):
        ref, barrier = f"wamid.{payload['to']}", threading.Barrier(3)
        for _ in range(2):
            threads.append(threading.Thread(target=callback, args=(ref, payload["to"], barrier)))
            threads[-1].start()
        barrier.wait()
        return {"messages": [{"id": ref}]}

    monkeypatch.setattr(whatsapp.meta, "post", answer)
    for n in range(people):
        checkup(phone=f"+3556933300{n:02}")
    assert messaging.run(NOW) == people
    for t in threads:
        t.join()
    assert codes == [200] * 2 * people
    assert list(Message.objects.values_list("status", flat=True)) == [S.DELIVERED] * people
    assert not WhatsAppReceipt.objects.exists()
