"""Free per clinic (owner, 2026-12-16; 2026-12-17: a trial and a pilot are the same thing). On the panel a clinic is
free with no end date, free until a date, paid until a date, or must pay now (grace starts today, no waiting for
midnight); panel and copy agree; every other clinic keeps its own rules. Synthetic clinics; the "clinic's copy" is
this test site."""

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
    return client.post(reverse("core:clinic_billing", args=[clinic.pk]), data, follow=True).content.decode()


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


def test_the_owner_sees_free_not_a_price(client, django_user_model, settings):
    settings.KARTELA_PLAN, settings.KARTELA_CONFIG_VERSION = "pro", 1
    client.force_login(django_user_model.objects.create_superuser("owner", password="x" * 12))
    page = reverse("core:settings")
    assert "79" in client.get(page).content.decode().split("kartela-plan")[1][:400]
    control.set_paid_until(None, pilot=(True, PAST))
    shown = client.get(page).content.decode().split("kartela-plan")[1][:400]
    assert "free, nothing is charged" in shown and "79" not in shown
    control.set_paid_until(None, trial=FUTURE, pilot=(False, None))  # free until a date: the same words
    shown = client.get(page).content.decode().split("kartela-plan")[1][:600]
    assert "free, nothing is charged" in shown and "79" not in shown and f"Free until {FUTURE:%d.%m.%Y}" in shown


# ---------- the operator's panel ----------

def test_a_new_clinic_free_with_no_end_reaches_the_copy_and_agrees(client, operator, network):
    url = reverse("core:clinic_new")
    base = {**NEW, "domain": "smile.kartela.al", "free_until": "", "control_key": KEY}
    assert "has not passed" in client.post(url, {**base, "free_until": str(PAST)}).content.decode()
    assert not ManagedClinic.objects.exists()
    network["online"] = False
    client.post(url, {**base, "free_pilot": "on"})
    clinic = ManagedClinic.objects.get()
    assert clinic.free_pilot and clinic.pilot_pending and not clinic.trial_until
    plans.retry_pending()
    clinic.refresh_from_db()
    assert clinic.pilot_pending
    network["online"] = True
    plans.retry_pending(timezone.now() + timedelta(hours=7))
    clinic.refresh_from_db()
    assert not clinic.pilot_pending and (copy().free_pilot, copy().pilot_review_on) == (True, None)
    assert readiness(clinic, control.fetch(clinic))["free_ok"]
    Subscription.objects.update(free_pilot=False)  # the two no longer say the same
    assert not readiness(clinic, control.fetch(clinic))["free_ok"]
    assert "says something else about free or paid" in client.get(reverse("core:clinics")).content.decode()


def test_a_new_clinic_free_until_a_date_is_a_trial_not_a_pilot(client, operator):
    client.post(reverse("core:clinic_new"), {**NEW, "slug": "beta", "free_until": str(FUTURE), "free_pilot": "on"})
    clinic = ManagedClinic.objects.get()
    assert clinic.trial_until == FUTURE and clinic.trial_pending and not clinic.free_pilot and not clinic.pilot_pending


def test_free_then_free_until_then_paid_then_must_pay_now(client, operator, network):
    clinic = control.add_clinic("Smile", ONLINE_HOST, KEY, "klinika")
    ran_out = TODAY - timedelta(days=3)  # old dates that ran out (in grace: "paused" would close this site, the panel too)
    control.set_paid_until(ran_out, trial=ran_out)
    assert "is free, with no end date" in setting(client, clinic, action="free", free_until="")
    assert state() == ("pilot", None) and copy().trial_until is None
    assert "Free, no end date" in client.get(reverse("core:clinics")).content.decode()

    assert "is free until" in setting(client, clinic, action="free", free_until=str(FUTURE))
    clinic.refresh_from_db()
    assert (clinic.free_pilot, clinic.trial_until, clinic.trial_pending) == (False, FUTURE, False)
    assert state() == ("trial", FUTURE) and not copy().free_pilot
    assert state(FUTURE + timedelta(days=1))[0] == "grace"  # after the free days it must pay, by itself

    for data, words in (({"action": "free", "free_until": "x"}, "Choose a date"),
                        ({"action": "free", "free_until": str(PAST)}, "has not passed"),
                        ({"action": "paid", "paid_until": ""}, "Choose a date"),
                        ({"action": "due"}, "tick the box"), ({"action": "other"}, "Choose a date")):
        assert words in setting(client, clinic, **data)
    assert state() == ("trial", FUTURE)

    network["online"] = False
    assert "did not confirm, nothing changed" in setting(client, clinic, action="paid", paid_until=str(FUTURE))
    network["online"] = True
    plans.retry_pending(timezone.now() + timedelta(days=2))
    clinic.refresh_from_db()
    assert clinic.trial_until == FUTURE and state() == ("trial", FUTURE)  # nothing was half done or tried again

    later = FUTURE + timedelta(days=30)
    assert f"paid until {later:%d.%m.%Y}" in setting(client, clinic, action="paid", paid_until=str(later))
    clinic.refresh_from_db()
    assert clinic.trial_until is None and copy().trial_until is None and state() == ("paid", later)

    page = setting(client, clinic, action="due", confirm="yes")
    yesterday = TODAY - timedelta(days=1)
    grace = yesterday + timedelta(days=14)
    assert f"must pay now. Grace until {grace:%d.%m.%Y}" in page
    assert copy().paid_until == yesterday and state() == ("grace", grace) and status() == ("overdue", grace)
    assert state(grace + timedelta(days=1))[0] == "paused"
    page = client.get(reverse("core:clinics")).content.decode()
    assert f"Must pay: grace until {grace:%d.%m.%Y}" in page and 'value="due"' not in page  # pressed once is enough


def test_must_pay_now_ends_a_free_pilot_at_once(client, operator, network):
    clinic = control.add_clinic("Smile", ONLINE_HOST, KEY, "klinika")
    setting(client, clinic, action="free", free_until="")
    assert state()[0] == "pilot"
    setting(client, clinic, action="due", confirm="yes")
    clinic.refresh_from_db()
    assert not clinic.free_pilot and not copy().free_pilot and state()[0] == "grace"
    changes = AuditLog.objects.filter(content_type__model="managedclinic", changes__has_key="free_pilot", user=operator)
    assert [c.changes["free_pilot"] for c in changes.order_by("pk")] == [[False, True], [True, False]]


@pytest.mark.parametrize("grace", [0, 3])
def test_must_pay_now_with_the_grace_days_chosen(client, operator, network, grace):
    """Owner, 2026-12-17: the grace is chosen when asking for payment; none = read-only from today (ending a clinic)."""
    clinic = control.add_clinic("Smile", ONLINE_HOST, KEY, "klinika")
    page = setting(client, clinic, action="due", confirm="yes", grace=str(grace))
    if grace == 0:  # this test site is the clinic's copy too, so it is paused at once
        assert state()[0] == "paused" and copy().paid_until == TODAY - timedelta(days=15)
    else:
        assert state() == ("grace", TODAY + timedelta(days=grace - 1)) and state(TODAY + timedelta(days=grace))[0] == "paused"


def test_must_pay_now_with_the_pays_immediately_tick(client, operator, network):
    """Owner, 2026-12-17: a tick for "pays immediately, no grace": it wins over the grace days in the list."""
    clinic = control.add_clinic("Smile", ONLINE_HOST, KEY, "klinika")
    assert 'name="no_grace"' in client.get(reverse("core:clinics")).content.decode()
    setting(client, clinic, action="due", confirm="yes", grace="14", no_grace="yes")  # this site is the copy: paused
    assert state()[0] == "paused" and copy().paid_until == TODAY - timedelta(days=15)


def test_a_new_clinic_gets_its_address_from_the_short_name(client, operator, settings):
    settings.KARTELA_DOMAIN = "2.28.204.105.sslip.io"
    client.post(reverse("core:clinic_new"), {**NEW, "slug": "Smile", "domain": "", "free_until": ""})
    assert ManagedClinic.objects.get().url == "https://smile.2.28.204.105.sslip.io"


def test_two_clinics_one_free_one_offline(client, operator, network):
    smile = control.add_clinic("Smile", ONLINE_HOST, KEY, "klinika")
    other = control.add_clinic("Denta", "https://denta.kartela.al", "d" * 43, "klinika")  # offline in this test
    other.trial_until = PAST
    other.save()
    setting(client, smile, action="free", free_until="")
    other.refresh_from_db()
    assert copy().free_pilot and not other.free_pilot and not other.pilot_pending and other.trial_until == PAST
    page = setting(client, other, action="free", free_until="")
    assert "did not take it yet, it is sent again by itself" in page and copy().trial_until is None
    other.refresh_from_db()
    assert other.free_pilot and other.pilot_pending and other.trial_pending and other.trial_until is None
    smile.refresh_from_db()
    assert smile.free_pilot and not smile.pilot_pending
    page = client.get(reverse("core:clinics")).content.decode()
    assert 'data-billing="pilot"' in page and 'data-billing="unknown"' in page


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
    url = reverse("core:clinic_billing", args=[clinic.pk])
    assert client.get(url).status_code == 405
    for user in (None, django_user_model.objects.create_superuser("boss", password="x" * 12),
                 django_user_model.objects.create_user("desk", password="x" * 12)):
        visitor = Client()
        if user:
            visitor.force_login(user)
        assert visitor.post(url, {"action": "free"}).status_code in (302, 404)
    control.archive_clinic(clinic)
    assert client.post(url, {"action": "free"}).status_code == 404
    clinic.refresh_from_db()
    assert not clinic.free_pilot


def test_a_replaced_installation_takes_no_change(client, operator, network):
    clinic = control.add_clinic("Smile", ONLINE_HOST, KEY, "klinika")
    ManagedClinic.objects.filter(pk=clinic.pk).update(installation_id="another", free_pilot=True)
    for data in ({"action": "free", "free_until": ""}, {"action": "paid", "paid_until": str(FUTURE)},
                 {"action": "due", "confirm": "yes"}):
        assert "does not match" in setting(client, clinic, **data)
    assert not Subscription.objects.exists()
