import hmac
import json
import time
from datetime import timedelta

import pytest
from django.test import Client
from django.utils import timezone

from apps.core import control, paddle_sandbox as paddle
from .test_control import operator  # noqa: F401

pytestmark = pytest.mark.django_db


def test_closed_by_default(client):
    assert client.post("/sandbox/paddle/events/").status_code == 404


def test_sandbox_payment(client, operator, monkeypatch, settings):
    settings.KARTELA_OPERATOR = True
    monkeypatch.setenv("PADDLE_SANDBOX_KEY", "pdl_sdbx_apikey_dummy")
    monkeypatch.setenv("PADDLE_SANDBOX_SECRET", "test")
    monkeypatch.setenv("PADDLE_TEST_INSTALLATION", "example")
    monkeypatch.setenv("PADDLE_SANDBOX_PRO", "pri_fake")
    clinic = control.add_clinic("Sample", "https://smile.kartela.test", "k"*43, "pro")
    clinic.installation_id = "example"
    clinic.identity_confirmed_at = timezone.now()
    clinic.save()
    now = timezone.now()
    txn = "txn_" + "a"*26
    data = {"id": txn, "status": "completed", "subscription_id": "sub_fake",
            "billing_period": {"starts_at": (now-timedelta(days=1)).isoformat(),
                               "ends_at": (now+timedelta(days=29)).isoformat()},
            "details": {"totals": {"grand_total": "7900"}},
            "payments": [{"amount": "7900", "status": "captured"}]}

    def fake(path, payload=None):
        if payload:
            data.update(payload)
            data["items"][0]["price"] = {"id": "pri_fake", "billing_cycle": {"interval": "month", "frequency": 1}}
            return {"checkout": {"url": "https://checkout.example.test"}}
        assert path == "transactions/" + txn
        return data

    state = {"installation_id": "example", "applied": True, "paid_until": None, "free_pilot": False}
    sent = []

    def push(c, end):
        sent.append(c.pk)
        state["paid_until"] = end
        return end

    monkeypatch.setattr(control, "fetch", lambda c: state)
    monkeypatch.setattr(control, "push_paid_until", push)
    monkeypatch.setattr(paddle, "api", fake)
    link = f"/sandbox/paddle/{clinic.pk}/checkout/"
    assert client.post(link).status_code == 200
    body = json.dumps({"event_type": "transaction.completed", "data": {"id": txn}}).encode()

    def notify(secret=b"test", age=0):
        ts = str(int(time.time()) - age)
        sig = hmac.digest(secret, ts.encode()+b":"+body, "sha256").hex()
        return Client(enforce_csrf_checks=True).post("/sandbox/paddle/events/", body,
            content_type="application/json", HTTP_PADDLE_SIGNATURE=f"ts={ts};h1={sig}").status_code

    assert notify(b"wrong") == notify(age=60) == 403
    for field, bad in [("status", "past_due"), ("currency_code", "USD"), ("payments", [])]:
        old = data[field]
        data[field] = bad
        assert notify() == 400
        data[field] = old
    state["free_pilot"] = True
    assert notify() == 400
    state["free_pilot"] = False
    state["installation_id"] = "other"
    assert notify() == 400
    state["installation_id"] = "example"
    assert sent == []
    assert notify() == notify() == 200
    assert sent == [clinic.pk] and state["paid_until"] > timezone.localdate()
    clinic.free_pilot = True
    clinic.save()
    assert client.post(link).status_code == 409
    assert notify() == 400
