"""Automatic Klinika reminders by WhatsApp (owner's choice 2026-12-10). Meta is never called: `meta.post` is replaced."""

from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.clinic import whatsapp
from apps.clinic.models import Receipt, WhatsAppMessage, WhatsAppSettings
from apps.core import secrets
from apps.marketing.meta import MetaError
from apps.people.models import Person
from apps.people.services import add_follow_up

from .test_clinic import post, staff  # noqa: F401  (fixtures)

pytestmark = pytest.mark.django_db


@pytest.fixture
def sent(monkeypatch):
    """Every message 'sent' to Meta: (path, payload)."""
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
    c.active, c.phone_number_id, c.token_encrypted = True, "123456", secrets.encrypt("secret-token")
    c.save()
    return c


def checkup(days_ago=0, phone="+355691234567", rule="klinika:1"):
    person = Person.objects.create(first_name="Besa", last_name="Hoxha", phone=phone)
    return add_follow_up(person, timezone.localdate() - timedelta(days=days_ago), reason="Kontroll", rule_key=rule)


def test_nothing_is_sent_until_it_is_switched_on(sent):
    checkup()
    assert whatsapp.send_due_reminders() == 0 and sent == []


def test_a_due_check_up_goes_once_with_the_name_and_clinic(sent, config):
    reminder = checkup()
    assert whatsapp.send_due_reminders() == 1
    path, payload = sent[0]
    assert path == "123456/messages" and payload["to"] == "355691234567"
    assert payload["template"]["name"] == "kujtese_kontrolli" and payload["template"]["language"]["code"] == "sq"
    assert payload["template"]["components"][0]["parameters"][0]["text"] == "Besa"
    assert WhatsAppMessage.objects.get(follow_up=reminder).ok
    assert whatsapp.send_due_reminders() == 0 and len(sent) == 1  # safe to run twice


def test_old_future_and_no_phone_reminders_are_left_alone(sent, config):
    checkup(days_ago=5, rule="klinika:1")
    checkup(days_ago=-3, rule="klinika:2")
    checkup(phone="", rule="klinika:3")
    add_follow_up(Person.objects.create(first_name="Lead", phone="+355690000000"), timezone.localdate(), reason="call")
    assert whatsapp.send_due_reminders() == 0 and sent == []


def test_a_failure_is_tried_again_at_most_three_times(monkeypatch, config):
    def refuse(path, token, payload):
        raise MetaError("Template not approved")

    monkeypatch.setattr(whatsapp.meta, "post", refuse)
    reminder = checkup()
    for _ in range(4):
        whatsapp.send_due_reminders()
    message = WhatsAppMessage.objects.get(follow_up=reminder)
    assert (message.ok, message.tries, message.error) == (False, 3, "Template not approved")
    assert WhatsAppSettings.get().last_error == "Template not approved"


def test_pay_the_rest_sends_the_amount_and_not_when_paid(sent, config, staff):
    post(staff, paid="4000", pay_by=timezone.localdate().isoformat())  # 10,000 lek, 6,000 still to pay
    assert whatsapp.send_due_reminders() == 1
    params = [p["text"] for p in sent[0][1]["template"]["components"][0]["parameters"]]
    assert sent[0][1]["template"]["name"] == "kujtese_pagese" and params[0] == "Arta" and params[2] == "6.000 Lek"
    assert "✓" in staff.get(reverse("clinic:home")).content.decode()


def test_no_payment_reminder_once_the_rest_is_paid(sent, config, staff):
    from apps.finance.models import Payment

    post(staff, paid="4000", pay_by=timezone.localdate().isoformat())
    receipt = Receipt.objects.get()
    Payment.objects.create(person=receipt.visit.person, visit=receipt.visit, amount=6000, currency="ALL",
                           date=timezone.localdate(), method="cash")
    assert whatsapp.send_due_reminders() == 0 and sent == []


def test_settings_page_is_owner_only_and_keeps_the_key_secret(client, django_user_model, staff):
    assert staff.get(reverse("clinic:whatsapp")).status_code == 404
    client.force_login(django_user_model.objects.create_user("boss", password="x" * 12, is_staff=True, is_superuser=True))
    data = {"action": "save", "active": "on", "phone_number_id": "987", "token": "tok-123",
            "checkup_template": "kujtese_kontrolli", "payment_template": "kujtese_pagese", "language": "sq"}
    assert client.post(reverse("clinic:whatsapp"), data).status_code == 302
    c = WhatsAppSettings.get()
    assert c.ready and c.token == "tok-123" and "tok-123" not in c.token_encrypted
    data["token"] = ""  # empty keeps the saved key
    client.post(reverse("clinic:whatsapp"), data)
    assert WhatsAppSettings.get().token == "tok-123"
    assert "tok-123" not in client.get(reverse("clinic:whatsapp")).content.decode()


def test_switching_on_without_a_key_is_refused(client, django_user_model):
    client.force_login(django_user_model.objects.create_user("boss", password="x" * 12, is_staff=True, is_superuser=True))
    data = {"action": "save", "active": "on", "phone_number_id": "", "token": "", "checkup_template": "a",
            "payment_template": "b", "language": "sq"}
    assert client.post(reverse("clinic:whatsapp"), data).status_code == 200 and not WhatsAppSettings.get().active

