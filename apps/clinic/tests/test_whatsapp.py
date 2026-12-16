"""WhatsApp (Meta's Cloud API) and e-mail as N1 channels, with MESSAGES_LIVE on. Meta is never called: `meta.post` is
replaced; e-mail goes to Django's in-memory test mailbox. Synthetic patients only."""

from datetime import datetime, time, timedelta
from urllib.error import URLError

import pytest
from django.core import mail
from django.urls import reverse
from django.utils import timezone

from apps.clinic import messaging, whatsapp
from apps.clinic.models import Message, MessagingSettings, WhatsAppSettings
from apps.core import secrets
from apps.marketing.meta import MetaError
from apps.people.models import Person
from apps.people.services import add_follow_up, make_patient

from .test_clinic import post, staff  # noqa: F401  (fixtures)

pytestmark = pytest.mark.django_db
NOW = timezone.make_aware(datetime.combine(timezone.localdate() + timedelta(days=1), time(10)))


@pytest.fixture
def sent(monkeypatch, settings):
    """Every message 'sent' to Meta: (path, payload)."""
    settings.MESSAGES_LIVE = True
    calls = []

    def fake_post(path, token, payload):
        assert token == "secret-token"
        calls.append((path, payload))
        return {"messages": [{"id": f"wamid.{len(calls)}"}]}

    monkeypatch.setattr(whatsapp.meta, "post", fake_post)
    return calls


@pytest.fixture
def config():
    c = WhatsAppSettings.get()
    c.phone_number_id, c.token_encrypted = "123456", secrets.encrypt("secret-token")
    c.save()
    m = MessagingSettings.get()
    m.active = m.whatsapp = m.email = True
    m.save()
    return m


def checkup(phone="+355691234567", **extra):
    person = Person.objects.create(first_name="Besa", last_name="Hoxha", phone=phone, consent_whatsapp=True, **extra)
    make_patient(person)
    return add_follow_up(person, NOW.date(), reason="Kontroll", rule_key=f"klinika:{person.pk}")


def test_nothing_is_sent_until_it_is_switched_on(sent):
    checkup()
    assert messaging.run(NOW) == 0 and sent == []


def test_a_due_check_up_goes_once_with_the_name_and_clinic(sent, config):
    checkup()
    assert messaging.run(NOW) == 1
    path, payload = sent[0]
    assert path == "123456/messages" and payload["to"] == "355691234567"
    assert payload["template"]["name"] == "kujtese_kontrolli" and payload["template"]["language"]["code"] == "sq"
    assert payload["template"]["components"][0]["parameters"][0]["text"] == "Besa"
    assert Message.objects.get().provider_id == "wamid.1"
    assert messaging.run(NOW + timedelta(minutes=5)) == 0 and len(sent) == 1  # safe to run twice


def test_no_consent_or_no_phone_or_not_set_up_sends_nothing(sent, config):
    checkup(phone="")
    person = Person.objects.create(first_name="No", phone="+355690000001")
    add_follow_up(person, NOW.date(), reason="Kontroll", rule_key=f"klinika:{person.pk}")
    assert messaging.run(NOW) == 0
    WhatsAppSettings.objects.update(token_encrypted="")  # live, but WhatsApp not set up: the channel cannot send
    checkup(phone="+355690000002")
    assert messaging.run(NOW) == 0 and sent == []


def test_meta_refusing_goes_to_email_when_agreed(monkeypatch, sent, config):
    def refuse(path, token, payload):
        raise MetaError("Template not approved", status=400)

    monkeypatch.setattr(whatsapp.meta, "post", refuse)
    checkup(consent_email=True, email="besa@example.test")
    messaging.run(NOW)
    message = Message.objects.get()
    assert message.status == Message.Status.SENT and message.channel == "email"
    assert [a.result for a in message.attempts.all()] == ["failed", "sent"]
    assert len(mail.outbox) == 1 and mail.outbox[0].to == ["besa@example.test"] and "Besa" in mail.outbox[0].body


def test_meta_unreachable_is_retried_and_a_lost_answer_is_not(monkeypatch, sent, config):
    answers = iter([MetaError("down", status="network"), MetaError("lost", status="unknown")])

    def flaky(path, token, payload):
        raise next(answers)

    monkeypatch.setattr(whatsapp.meta, "post", flaky)
    checkup()
    messaging.run(NOW)
    assert Message.objects.get().status == Message.Status.PENDING
    messaging.run(NOW + timedelta(minutes=15))
    assert Message.objects.get().status == Message.Status.UNKNOWN
    messaging.run(NOW + timedelta(minutes=60))
    assert Message.objects.get().attempts.count() == 2  # never a third try by itself


@pytest.mark.parametrize(("failure", "expected"), [
    (URLError(ConnectionRefusedError()), "pending"),
    (URLError(TimeoutError()), "unknown"),
])
def test_real_transport_error_classification(monkeypatch, config, settings, failure, expected):
    settings.MESSAGES_LIVE = True

    def fail_locally(*args, **kwargs):
        raise failure

    monkeypatch.setattr(whatsapp.meta.urllib.request, "urlopen", fail_locally)
    checkup(consent_email=True, email="besa@example.test")
    messaging.run(NOW)
    assert Message.objects.get().status == expected
    assert not getattr(mail, "outbox", [])


def test_missing_meta_message_id_does_not_retry_or_fall_back(monkeypatch, sent, config):
    monkeypatch.setattr(whatsapp.meta, "post", lambda *args: {"messages": [{}]})
    checkup(consent_email=True, email="besa@example.test")
    messaging.run(NOW)
    assert Message.objects.get().status == Message.Status.UNKNOWN
    assert messaging.run(NOW + timedelta(minutes=20)) == 0
    assert Message.objects.get().attempts.count() == 1
    assert not getattr(mail, "outbox", [])


def test_pay_the_rest_sends_the_amount(sent, config, staff):
    post(staff, paid="4000", pay_by=timezone.localdate().isoformat())  # 10,000 lek, 6,000 still to pay; due today
    Person.objects.filter(first_name="Arta").update(consent_whatsapp=True)
    assert messaging.run(NOW) == 1
    params = [p["text"] for p in sent[0][1]["template"]["components"][0]["parameters"]]
    assert sent[0][1]["template"]["name"] == "kujtese_pagese" and params[0] == "Arta" and params[2] == "6.000 Lek"
    assert "✓" in staff.get(reverse("clinic:home")).content.decode()


def test_settings_page_is_owner_only_and_keeps_the_key_secret(client, django_user_model, staff):
    assert staff.get(reverse("clinic:whatsapp")).status_code == 404
    client.force_login(django_user_model.objects.create_user("boss", password="x" * 12, is_staff=True, is_superuser=True))
    data = {"action": "save", "phone_number_id": "987", "token": "tok-123", "confirm_template": "a",
            "reminder_template": "b", "cancel_template": "c", "aftercare_template": "d",
            "checkup_template": "kujtese_kontrolli", "payment_template": "kujtese_pagese"}
    assert client.post(reverse("clinic:whatsapp"), data).status_code == 302
    c = WhatsAppSettings.get()
    assert c.ready and c.token == "tok-123" and "tok-123" not in c.token_encrypted
    data["token"] = ""  # empty keeps the saved key
    client.post(reverse("clinic:whatsapp"), data)
    assert WhatsAppSettings.get().token == "tok-123"
    assert "tok-123" not in client.get(reverse("clinic:whatsapp")).content.decode()
