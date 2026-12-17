"""P2b: a clinic's copy receives a versioned package (receipt only) and the operator records a matching
acknowledgement. Synthetic clinics only; the "other copy" is this test site (see test_control._route_to_test_client)."""

import json
import urllib.error
from datetime import date
from decimal import Decimal

import pytest
from django.test import override_settings
from django.urls import reverse

from apps.audit.models import AuditLog
from apps.core import control, plans
from apps.core.models import ClinicPackage, ManagedClinic, Subscription

from .test_control import KEY, _route_to_test_client, bearer

pytestmark = pytest.mark.django_db
URL = "/kartela/package/"


def send(client, version, plan="klinika", overrides=None, price="", key=KEY):
    return client.post(URL, {"plan": plan, "config_version": version,
                             "module_overrides": json.dumps(overrides or {}), "monthly_price_eur": price}, **bearer(key))


@pytest.fixture
def operator(client, django_user_model, settings):
    user = django_user_model.objects.create_user("platform")
    settings.KARTELA_OPERATOR, settings.KARTELA_OPERATOR_ID = True, user.pk
    client.force_login(user)
    return user


@override_settings(KARTELA_CONTROL_KEY=KEY, KARTELA_PLAN="klinika", KARTELA_CONFIG_VERSION=1, PAID_UNTIL=None)
def test_the_copy_stores_newer_answers_retries_and_refuses_older_or_different(client):
    Subscription.objects.create(paid_until=date(2027, 5, 31))
    history = AuditLog.objects.filter(content_type__app_label="core", content_type__model="subscription")
    subscription_history = list(history.values_list("pk", flat=True))
    assert subscription_history
    assert send(client, 2, key="wrong").status_code == 404
    assert client.get(URL, **bearer()).status_code == 405

    first = send(client, 2, overrides={"preventiva": True}, price="49")
    assert first.status_code == 200 and first["Cache-Control"] == "no-store"
    assert first.json() == {"status": "stored", "enforced": False, "plan": "klinika", "config_version": 2,
                            "module_overrides": {"preventiva": True}, "monthly_price_eur": "49.00"}
    again = send(client, 2, overrides={"preventiva": True}, price="49.00")  # the operator's retry
    assert again.status_code == 200 and again.json()["status"] == "unchanged"
    assert ClinicPackage.objects.count() == 1 and AuditLog.objects.filter(object_repr="klinika v2").count() == 1

    conflict = send(client, 2, plan="pro")
    assert conflict.status_code == 409 and conflict.json()["error"] == "conflict"
    older = send(client, 1)
    assert older.status_code == 409 and older.json()["error"] == "older" and older.json()["config_version"] == 2
    for bad in [dict(version=3, overrides={"campaigns": True}), dict(version=0), dict(version="x"),
                dict(version=3, plan="gold"), dict(version=3, price="nan"), dict(version=3, price="-1"),
                dict(version=2**31)]:
        assert send(client, **bad).status_code == 400, bad
    assert client.post(URL, {"plan": "pro", "config_version": 3, "module_overrides": "[]"}, **bearer()).status_code == 400

    package = ClinicPackage.objects.get()
    assert (package.plan, package.config_version, package.monthly_price_eur) == ("klinika", 2, Decimal("49.00"))
    assert Subscription.objects.get().paid_until == date(2027, 5, 31)  # the date and its history are untouched
    assert list(history.values_list("pk", flat=True)) == subscription_history
    status = client.get(reverse("core:control_status"), **bearer()).json()
    assert (status["plan"], status["config_version"], status["module_overrides"]) == ("klinika", 2, {"preventiva": True})
    assert status["package_enforced"] is False and status["paid_until"] == "2027-05-31"


@override_settings(KARTELA_CONTROL_KEY=KEY, KARTELA_PLAN="pro", KARTELA_CONFIG_VERSION=1)
def test_the_version_in_the_settings_counts_until_a_package_arrives(client):
    assert send(client, 1, plan="klinika").status_code == 409  # same version, different plan
    assert send(client, 1, plan="pro").json()["status"] == "unchanged"
    assert not ClinicPackage.objects.exists()
    assert send(client, 2, plan="pro", price="0").json()["monthly_price_eur"] == "0.00"  # pilot price


@override_settings(KARTELA_CONTROL_KEY=KEY, KARTELA_PLAN="", KARTELA_CONFIG_VERSION=0, PAID_UNTIL=None,
                   PAID_GRACE_DAYS=14)
def test_a_paused_copy_still_receives_its_package_and_stays_paused(client):
    from apps.core.subscription import status

    Subscription.objects.create(paid_until=date(2020, 1, 31))
    assert status()[0] == "paused"
    assert send(client, 1, plan="pro").json()["status"] == "stored"
    assert status()[0] == "paused" and Subscription.objects.get().paid_until == date(2020, 1, 31)


def test_the_acknowledgement_must_repeat_every_field():
    sent = {"plan": "klinika", "config_version": 2, "module_overrides": {"preventiva": True},
            "monthly_price_eur": Decimal("49.00")}
    answer = {"status": "stored", **plans.as_json(sent)}
    assert plans.acknowledges(answer, sent) and plans.acknowledges({**answer, "monthly_price_eur": "49"}, sent)
    for wrong in [{"status": "error"}, {"plan": "pro"}, {"config_version": 3}, {"config_version": "2"},
                  {"module_overrides": {}}, {"monthly_price_eur": None}, {"monthly_price_eur": "sNaN"},
                  {"monthly_price_eur": "abc"}, {"monthly_price_eur": 49.0},
                  {"module_overrides": {"preventiva": 1}}, {"plan": None}, {"config_version": 2.0}]:
        assert not plans.acknowledges({**answer, **wrong}, sent), wrong
    assert not plans.acknowledges([answer], sent) and not plans.acknowledges(None, sent)

    first = {"plan": "pro", "config_version": 1, "module_overrides": {}, "monthly_price_eur": None}
    ok = {"status": "unchanged", **plans.as_json(first)}
    assert plans.acknowledges(ok, first)
    assert not plans.acknowledges({**ok, "config_version": True}, first)  # True == 1 in Python
    for key in plans.ACK_KEYS:  # a missing field fails, even the price when none was sent
        assert not plans.acknowledges({k: v for k, v in ok.items() if k != key}, first), key


@override_settings(KARTELA_PLAN="", KARTELA_CONFIG_VERSION=0)
def test_a_first_delivery_never_overwrites_one_inserted_meanwhile(monkeypatch):
    """Two first deliveries: ours read "no row", the other inserted v2 before our save. The insert fails, the retry
    compares under the lock and refuses; a plain save() with pk 1 would have overwritten the other one."""
    ClinicPackage.objects.create(plan="pro", config_version=2)  # the other delivery, already in
    real, calls = plans._locked_row, []

    def missed_it_once():
        calls.append(1)
        return None if len(calls) == 1 else real()

    monkeypatch.setattr(plans, "_locked_row", missed_it_once)
    with pytest.raises(plans.Refused) as refused:
        plans.receive({"plan": "klinika", "config_version": 2, "module_overrides": {}, "monthly_price_eur": None})
    assert refused.value.reason == "conflict" and len(calls) == 2
    assert ClinicPackage.objects.get().plan == "pro"

    calls.clear()  # the same race with a newer version: stored on the retry, over the locked row
    status, now = plans.receive({"plan": "klinika", "config_version": 3, "module_overrides": {}, "monthly_price_eur": None})
    assert (status, now["config_version"], len(calls)) == ("stored", 3, 2) and ClinicPackage.objects.count() == 1


@override_settings(KARTELA_CONTROL_KEY=KEY, KARTELA_PLAN="", KARTELA_CONFIG_VERSION=0, PAID_UNTIL=None)
def test_operator_sends_retries_and_an_offline_copy_stays_pending(client, operator, monkeypatch):
    _route_to_test_client(monkeypatch)
    clinic = control.add_clinic("Smile", "https://smile.kartela.al", KEY, "klinika")
    plans.save_request(clinic.pk, "klinika", {"preventiva": True}, "49", 1)
    clinic.refresh_from_db()
    assert clinic.config_version == 2 and clinic.package_pending
    sync = reverse("core:clinic_package_sync", args=[clinic.pk])
    assert client.get(sync).status_code == 405

    page = client.post(sync, follow=True).content.decode()
    clinic.refresh_from_db()
    assert "received the Klinika package" in page and "Received by the clinic. Access may change immediately." in page
    assert clinic.acknowledged_version == 2 and clinic.acknowledged_at and not clinic.package_pending
    assert control.fetch(clinic)["applied"]
    history = AuditLog.objects.filter(object_repr__in=["Smile", "klinika v2"]).count()
    acknowledged_at = clinic.acknowledged_at
    client.post(sync)  # a retry of an acknowledged version: the copy answers "unchanged"
    clinic.refresh_from_db()
    assert ClinicPackage.objects.get().config_version == 2 and clinic.acknowledged_at == acknowledged_at
    assert AuditLog.objects.filter(object_repr__in=["Smile", "klinika v2"]).count() == history  # no duplicate entry

    plans.save_request(clinic.pk, "pro", {}, "0", 2)

    def offline(request, timeout=None):
        raise urllib.error.URLError("unreachable")

    monkeypatch.setattr(control.urllib.request, "urlopen", offline)
    client.post(sync)
    clinic.refresh_from_db()
    assert (clinic.config_version, clinic.acknowledged_version, clinic.package_pending) == (3, 2, True)
    assert ClinicPackage.objects.get().config_version == 2

    _route_to_test_client(monkeypatch)  # back online: the same button is the retry
    client.post(sync)
    clinic.refresh_from_db()
    assert clinic.acknowledged_version == 3 and ClinicPackage.objects.get().monthly_price_eur == Decimal("0.00")


@override_settings(KARTELA_PLAN="", KARTELA_CONFIG_VERSION=0)
def test_no_acknowledgement_on_a_mismatch_a_refusal_or_a_change_meanwhile(client, operator, monkeypatch):
    clinic = control.add_clinic("Smile", "https://smile.kartela.al", KEY, "klinika")
    sync = reverse("core:clinic_package_sync", args=[clinic.pk])

    monkeypatch.setattr(control, "_call", lambda *a: {"status": "stored", "plan": "pro", "config_version": 1,
                                                       "module_overrides": {}, "monthly_price_eur": None})
    assert "did not confirm the package" in client.post(sync, follow=True).content.decode()

    def refused(*args):
        raise control.ControlError("the copy holds a newer or different package")

    monkeypatch.setattr(control, "_call", refused)
    client.post(sync)

    def changed_meanwhile(target, sent):
        plans.save_request(target.pk, "pro", {}, None, 1)
        return {"status": "stored", **plans.as_json(sent)}

    monkeypatch.setattr(control, "push_package", changed_meanwhile)
    client.post(sync)
    clinic.refresh_from_db()
    assert clinic.acknowledged_version == 0 and clinic.config_version == 2 and clinic.package_pending


def test_the_boundaries(client, django_user_model, settings):
    settings.KARTELA_CONTROL_KEY = KEY
    user = django_user_model.objects.create_user("platform")
    settings.KARTELA_OPERATOR, settings.KARTELA_OPERATOR_ID = True, user.pk
    assert send(client, 1, plan="pro").status_code == 404  # the platform copy is not a clinic
    clinic = control.add_clinic("Smile", "https://smile.kartela.al", KEY, "klinika")
    client.force_login(django_user_model.objects.create_superuser("owner", password="x" * 12))
    assert client.post(reverse("core:clinic_package_sync", args=[clinic.pk])).status_code == 404
    client.force_login(user)
    clinic.archived_at = clinic.created_at
    clinic.save()
    assert client.post(reverse("core:clinic_package_sync", args=[clinic.pk])).status_code == 404
    assert not ClinicPackage.objects.exists() and ManagedClinic.objects.get().acknowledged_version == 0
