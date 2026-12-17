"""Free pilot per clinic (owner, 2026-12-16): free until the operator starts charging that very clinic; the review date
never charges, warns or pauses; panel and copy agree; every other clinic keeps its paid and trial rules. Synthetic
clinics; the "clinic's copy" is this test site."""

from datetime import date, timedelta

import pytest
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from apps.audit.models import AuditLog
from apps.core import control, plans
from apps.core.clinic_setup import readiness
from apps.core.models import ManagedClinic, Subscription
from apps.core.subscription import state, status

from .test_control import KEY, bearer
from .test_p2f import NEW, ONLINE_HOST, clean_settings, network, operator  # noqa: F401

pytestmark = pytest.mark.django_db
TODAY = timezone.localdate()
PAST, FUTURE = TODAY - timedelta(days=400), TODAY + timedelta(days=60)
COPY = reverse("core:control_paid_until")


def setting(client, clinic, **data):
    return client.post(reverse("core:clinic_pilot", args=[clinic.pk]), data, follow=True).content.decode()


def copy():
    return Subscription.objects.get()


# ---------- the clinic's copy ----------

def test_nothing_ends_a_pilot_by_itself_and_the_other_rules_are_unchanged(client):
    client.post(COPY, {"paid_until": str(PAST), "trial_until": str(PAST)}, **bearer())
    assert state()[0] == "paused"
    answer = client.post(COPY, {"free_pilot": "1", "pilot_review_on": str(PAST)}, **bearer()).json()
    assert answer == {"paid_until": str(PAST), "trial_until": str(PAST), "free_pilot": True, "pilot_review_on": str(PAST)}
    for day in (TODAY, PAST, FUTURE, date(2040, 1, 1)):  # before, on and long after the review and every old date
        assert state(day) == ("pilot", PAST) and status(day) == (None, None)
    client.post(COPY, {"free_pilot": "0"}, **bearer())  # without the pilot the stored dates count as before
    assert state()[0] == "paused" and copy().pilot_review_on is None
    assert AuditLog.objects.filter(content_type__model="subscription", action="update", changes__has_key="free_pilot").count() == 2


@pytest.mark.parametrize("data", [{"free_pilot": "yes"}, {"pilot_review_on": "2027-01-01"}, {"free_pilot": "1", "pilot_review_on": "x"},
                                  {"free_pilot": "0", "pilot_review_on": "2027-01-01"}, {"free_pilot": "1", "paid_until": "x"}])
def test_an_unclear_call_changes_nothing(client, data):
    assert client.post(COPY, data, **bearer()).status_code == 400 and not Subscription.objects.exists()


def test_only_the_key_sets_it_and_the_clinics_own_users_cannot(client, django_user_model):
    assert client.post(COPY, {"free_pilot": "1"}).status_code == 404
    client.force_login(django_user_model.objects.create_superuser("owner", password="x" * 12))
    assert client.post(COPY, {"free_pilot": "1"}).status_code == 404 and not Subscription.objects.exists()


def test_the_owner_sees_free_pilot_not_a_price(client, django_user_model, settings):
    settings.KARTELA_PLAN, settings.KARTELA_CONFIG_VERSION = "pro", 1
    client.force_login(django_user_model.objects.create_superuser("owner", password="x" * 12))
    page = reverse("core:settings")
    assert "79" in client.get(page).content.decode().split("kartela-plan")[1][:400]
    control.set_paid_until(None, pilot=(True, PAST))
    shown = client.get(page).content.decode().split("kartela-plan")[1][:400]
    assert "free pilot, nothing is charged" in shown and "79" not in shown


# ---------- the operator's panel ----------

def test_setup_with_a_free_pilot_reaches_the_copy_and_agrees(client, operator, network):
    url = reverse("core:clinic_new")
    base = {**NEW, "domain": "smile.kartela.al", "trial_days": "0", "control_key": KEY}
    assert "not both" in client.post(url, {**base, "free_pilot": "on", "trial_days": "14"}).content.decode()
    assert "belongs to a free pilot" in client.post(url, {**base, "pilot_review_on": str(FUTURE)}).content.decode()
    assert not ManagedClinic.objects.exists()
    network["online"] = False
    client.post(url, {**base, "free_pilot": "on", "pilot_review_on": str(FUTURE)})
    clinic = ManagedClinic.objects.get()
    assert clinic.free_pilot and clinic.pilot_pending and not clinic.trial_until
    plans.retry_pending()
    clinic.refresh_from_db()
    assert clinic.pilot_pending
    network["online"] = True
    plans.retry_pending(timezone.now() + timedelta(hours=7))
    clinic.refresh_from_db()
    assert not clinic.pilot_pending and (copy().free_pilot, copy().pilot_review_on) == (True, FUTURE)
    assert readiness(clinic, control.fetch(clinic))["pilot_ok"]
    Subscription.objects.update(pilot_review_on=PAST)  # the two no longer say the same
    assert not readiness(clinic, control.fetch(clinic))["pilot_ok"]
    assert "says something else about the pilot" in client.get(reverse("core:clinics")).content.decode()


def test_edit_expired_review_and_start_charging_only_on_purpose(client, operator, network):
    clinic = control.add_clinic("Smile", ONLINE_HOST, KEY, "klinika")
    assert "is a free pilot" in setting(client, clinic, pilot_review_on=str(PAST))
    control.set_paid_until(PAST, trial=PAST)  # both ran out long ago (set after: this site is panel and copy in one)
    page = client.get(reverse("core:clinics")).content.decode()
    assert "nothing changed by itself" in page and state() == ("pilot", PAST)
    assert "Choose a date" in setting(client, clinic, pilot_review_on="x")

    for data in ({"paid_until": str(FUTURE)}, {"confirm": "yes"}, {"confirm": "yes", "paid_until": str(PAST)}):
        assert "tick the box" in setting(client, clinic, action="charge", **data)
    network["online"] = False
    assert "stays a free pilot" in setting(client, clinic, action="charge", confirm="yes", paid_until=str(FUTURE))
    clinic.refresh_from_db()
    assert clinic.free_pilot and not clinic.pilot_pending
    network["online"] = True
    plans.retry_pending(timezone.now() + timedelta(days=2))
    assert state()[0] == "pilot"  # an end that did not arrive is never tried again by itself

    assert "charging starts" in setting(client, clinic, action="charge", confirm="yes", paid_until=str(FUTURE))
    clinic.refresh_from_db()
    assert not clinic.free_pilot and state() == ("paid", FUTURE)  # the old expired dates did not pause it for a moment
    assert state(FUTURE + timedelta(days=15))[0] == "paused"  # the usual rules from here on
    changes = AuditLog.objects.filter(content_type__model="managedclinic", changes__has_key="free_pilot", user=operator)
    assert [c.changes["free_pilot"] for c in changes.order_by("pk")] == [[False, True], [True, False]]


def test_two_clinics_one_free_one_paying(client, operator, network):
    smile = control.add_clinic("Smile", ONLINE_HOST, KEY, "klinika")
    other = control.add_clinic("Denta", "https://denta.kartela.al", "d" * 43, "klinika")  # offline in this test
    other.trial_until = PAST
    other.save()
    setting(client, smile, pilot_review_on="")
    other.refresh_from_db()
    assert copy().free_pilot and not other.free_pilot and not other.pilot_pending and other.trial_until == PAST
    page = setting(client, other, pilot_review_on=str(FUTURE))
    assert "did not take the free pilot yet" in page and copy().pilot_review_on is None  # nothing reached Smile
    smile.refresh_from_db()
    assert smile.free_pilot and smile.pilot_review_on is None
    page = client.get(reverse("core:clinics")).content.decode()
    assert page.count('data-pilot="on"') == 2


def test_an_older_copy_that_does_not_know_pilots_still_gets_its_package(client, operator, network, monkeypatch):
    clinic = control.add_clinic("Smile", ONLINE_HOST, KEY, "klinika")
    real = control._call

    def older(clinic_, path, data=None):
        if data and "free_pilot" in data:
            raise control.ControlError("the copy refused it as invalid")
        return real(clinic_, path, data)

    monkeypatch.setattr(control, "_call", older)
    ManagedClinic.objects.filter(pk=clinic.pk).update(free_pilot=True, pilot_pending=True)
    plans.retry_pending()
    clinic.refresh_from_db()
    assert not clinic.package_pending and clinic.pilot_pending


def test_only_the_operator_changes_it(client, operator, django_user_model):
    clinic = control.add_clinic("Smile", ONLINE_HOST, KEY, "klinika")
    url = reverse("core:clinic_pilot", args=[clinic.pk])
    assert client.get(url).status_code == 405
    for user in (None, django_user_model.objects.create_superuser("boss", password="x" * 12),
                 django_user_model.objects.create_user("desk", password="x" * 12)):
        visitor = Client()
        if user:
            visitor.force_login(user)
        assert visitor.post(url, {}).status_code in (302, 404)
    control.archive_clinic(clinic)
    assert client.post(url, {}).status_code == 404
    clinic.refresh_from_db()
    assert not clinic.free_pilot


def test_a_replaced_installation_takes_no_pilot_change(client, operator, network):
    clinic = control.add_clinic("Smile", ONLINE_HOST, KEY, "klinika")
    ManagedClinic.objects.filter(pk=clinic.pk).update(installation_id="another", free_pilot=True)
    for data in ({"pilot_review_on": str(FUTURE)}, {"action": "charge", "confirm": "yes", "paid_until": str(FUTURE)}):
        assert "does not match" in setting(client, clinic, **data)
    assert not Subscription.objects.exists()
