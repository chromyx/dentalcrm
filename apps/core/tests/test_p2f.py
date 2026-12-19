"""P2f: automatic package delivery, clinics made from the panel, trial/paid/grace/paused, Pilot 001, two clinics,
Google trips kept, Meta gap flagged. Synthetic clinics and people only; the "clinic's copy" is this test site."""

import io
import json
import urllib.error
from datetime import date, datetime, timedelta
from datetime import timezone as dt_timezone
from decimal import Decimal

import pytest
from django.core.management import call_command
from django.test import Client, override_settings
from django.urls import reverse
from django.utils import timezone

from apps.audit.models import AuditLog
from apps.core import control, modules, plans
from apps.core.models import ClinicPackage, ManagedClinic, Subscription
from apps.core.subscription import state, status

from .test_control import KEY, SameThread, bearer

pytestmark = pytest.mark.django_db
ONLINE_HOST = "https://smile.kartela.al"


@pytest.fixture(autouse=True)
def clean_settings(settings):
    settings.KARTELA_PLAN, settings.KARTELA_CONFIG_VERSION = "", 0
    settings.KARTELA_CONTROL_KEY, settings.PAID_UNTIL, settings.PAID_GRACE_DAYS = KEY, None, 14


@pytest.fixture
def operator(client, django_user_model, settings):
    user = django_user_model.objects.create_user("platform")
    settings.KARTELA_OPERATOR, settings.KARTELA_OPERATOR_ID = True, user.pk
    client.force_login(user)
    return user


@pytest.fixture
def network(monkeypatch):
    """smile.kartela.al answers from this test site while "online"; every other address never answers."""
    state_ = {"online": True}

    def urlopen(request, timeout=None):
        if not (state_["online"] and request.full_url.startswith(ONLINE_HOST + "/")):
            raise urllib.error.URLError("unreachable")
        path = request.full_url.removeprefix(ONLINE_HOST)
        headers = {"HTTP_AUTHORIZATION": request.get_header("Authorization")}
        with override_settings(KARTELA_OPERATOR=False, KARTELA_OPERATOR_ID=0):
            if request.data is not None:
                answer = Client().post(path, request.data.decode(), content_type="application/x-www-form-urlencoded",
                                       **headers)
            else:
                answer = Client().get(path, **headers)
        if answer.status_code != 200:
            raise urllib.error.HTTPError(request.full_url, answer.status_code, "", {}, io.BytesIO())
        return io.BytesIO(answer.content)

    monkeypatch.setattr(control.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(control, "ThreadPoolExecutor", SameThread)
    return state_


def back(clinic, minutes):
    """As if the last try was `minutes` ago."""
    clinic.refresh_from_db()
    clinic.last_sync_at = timezone.now() - timedelta(minutes=minutes)
    clinic.save(update_fields=["last_sync_at"])


def test_offline_copy_is_retried_with_waits_and_gets_the_version_once(client, operator, network):
    alpha = control.add_clinic("Smile", ONLINE_HOST, KEY, "klinika")
    plans.save_request(alpha.pk, "klinika", {"preventiva": True}, "49", 1)
    network["online"] = False
    assert plans.retry_pending() == {"sent": 0, "failed": 1, "waiting": 0}
    alpha.refresh_from_db()
    assert alpha.sync_attempts == 1 and "no answer" in alpha.last_sync_error and alpha.package_pending
    assert plans.retry_pending() == {"sent": 0, "failed": 0, "waiting": 1}  # waits 5 minutes before trying again
    assert [plans.wait_minutes(n) for n in (1, 2, 3, 8, 20)] == [5, 10, 20, 360, 360]

    alpha.package_requested_at = timezone.now() - timedelta(hours=2)
    alpha.save(update_fields=["package_requested_at"])
    assert alpha.unapplied_warning
    assert "is not applied yet" in client.get(reverse("core:clinics")).content.decode()

    network["online"] = True
    back(alpha, 6)
    assert plans.retry_pending()["sent"] == 1
    alpha.refresh_from_db()
    assert (alpha.acknowledged_version, alpha.sync_attempts, alpha.last_sync_error) == (2, 0, "")
    assert not alpha.unapplied_warning and ClinicPackage.objects.get().config_version == 2
    assert plans.retry_pending() == {"sent": 0, "failed": 0, "waiting": 0}  # nothing pending: nothing sent again
    assert AuditLog.objects.filter(object_repr="klinika v2").count() == 1  # stored once on the copy


def test_retries_run_only_on_the_platform(settings):
    settings.KARTELA_OPERATOR = False
    ManagedClinic.objects.create(name="X", url=ONLINE_HOST, plan="klinika", config_version=1)
    assert plans.retry_pending() == {"sent": 0, "failed": 0, "waiting": 0}
    assert ManagedClinic.objects.get().sync_attempts == 0


NEW = {"name": "Alpha Dental", "slug": "alpha", "domain": "", "admin_username": "arben", "admin_email": "",
       "contact": "synthetic contact", "language": "sq", "currency": "ALL", "plan": "klinika", "price": "49",
       "free_until": str(timezone.localdate() + timedelta(days=14)), "control_key": "", "module_preventiva": "on"}


def test_a_clinic_made_in_the_panel_is_never_made_twice(client, operator, django_user_model):
    from apps.core.secrets import decrypt

    page = reverse("core:clinic_new")
    first = client.post(page, NEW)
    clinic = ManagedClinic.objects.get()
    assert first.status_code == 302 and first.url == reverse("core:clinic_steps", args=[clinic.pk])
    assert (clinic.url, clinic.plan, clinic.module_overrides, clinic.monthly_price_eur) == (
        "https://alpha.kartela.al", "klinika", {"preventiva": True}, Decimal("49.00"))
    assert clinic.trial_until == timezone.localdate() + timedelta(days=14) and clinic.trial_pending
    assert clinic.config_version == 1 and clinic.package_pending and clinic.package_requested_at
    assert (clinic.language, clinic.currency, clinic.admin_username) == ("sq", "ALL", "arben")
    key = decrypt(clinic.token_encrypted)
    assert len(key) >= 32

    again = client.post(page, NEW)  # the same press again (a lost answer, a double click)
    assert again.url == first.url and ManagedClinic.objects.count() == 1
    other = client.post(page, {**NEW, "domain": "crm.other.al"})
    assert other.status_code == 200 and ManagedClinic.objects.count() == 1
    broken = client.post(page, {**NEW, "slug": "beta", "module_campaigns": "on"})  # Campaigns needs Leads
    assert broken.status_code == 200 and ManagedClinic.objects.count() == 1

    steps = client.get(first.url)
    text = steps.content.decode()
    assert steps["Cache-Control"] == "no-store" and key in text and "new_clinic alpha" in text and "arben" in text
    client.force_login(django_user_model.objects.create_superuser("owner", password="x" * 12))
    assert client.get(first.url).status_code == 404 and client.post(page, NEW).status_code == 404


def test_trial_paid_due_grace_paused_and_open_are_told_apart(client):
    assert state() == ("open", None) and status() == (None, None)
    answer = client.post(reverse("core:control_paid_until"), {"trial_until": "2027-01-31"}, **bearer())
    assert answer.json() == {"paid_until": None, "trial_until": "2027-01-31"}
    assert state(date(2027, 1, 10)) == ("trial", date(2027, 1, 31))
    assert state(date(2027, 1, 26)) == ("due", date(2027, 1, 31))
    assert state(date(2027, 2, 5)) == ("grace", date(2027, 2, 14)) and status(date(2027, 2, 5))[0] == "overdue"
    assert state(date(2027, 2, 20)) == ("paused", date(2027, 1, 31))
    client.post(reverse("core:control_paid_until"), {"paid_until": "2027-03-31"}, **bearer())
    assert state(date(2027, 2, 20)) == ("paid", date(2027, 3, 31))
    assert Subscription.objects.get().trial_until == date(2027, 1, 31)  # setting one date leaves the other alone
    assert client.post(reverse("core:control_paid_until"), {}, **bearer()).status_code == 400


def test_pause_and_reactivation_lose_nothing(client, django_user_model):
    from apps.people.models import Note, Person

    kept = Person.objects.create(first_name="Kept", last_name="Before")
    Note.objects.create(person=kept, text="Written before the pause")
    Subscription.objects.create(trial_until=timezone.localdate() - timedelta(days=30))
    assert state()[0] == "paused"
    owner = Client()
    owner.force_login(django_user_model.objects.create_superuser("owner", password="x" * 12))
    owner.post(reverse("people:note_add", args=[kept.pk]), {"text": "During the pause"})
    assert not Note.objects.filter(text="During the pause").exists()  # paused: read only
    assert owner.get(reverse("people:detail", args=[kept.pk])).status_code == 200
    paid = (timezone.localdate() + timedelta(days=31)).isoformat()
    assert client.post(reverse("core:control_paid_until"), {"paid_until": paid}, **bearer()).status_code == 200
    assert state()[0] == "paid"
    owner.post(reverse("people:note_add", args=[kept.pk]), {"text": "After reactivation"})
    assert set(Note.objects.filter(person=kept).values_list("text", flat=True)) == {
        "Written before the pause", "After reactivation"}  # nothing lost, saving works again


def test_two_clinics_overrides_reset_plan_change_and_one_offline(operator, network):
    from apps.core.secrets import decrypt

    alpha = control.add_clinic("Alpha", ONLINE_HOST, KEY, "klinika")
    beta = control.add_clinic("Beta", "https://beta.example.org", "b" * 43, "pro")
    plans.save_request(beta.pk, "pro", {}, "79", 1)

    def deliver(*args):
        plans.save_request(alpha.pk, *args)
        back(alpha, 400)
        back(beta, 400)
        plans.retry_pending()
        alpha.refresh_from_db()

    deliver("klinika", {"preventiva": True}, "49", 1)  # an extra module
    assert alpha.acknowledged_version == 2 and modules.enabled() - set(modules.OWN) == {"preventiva"}
    deliver("klinika", {}, None, 2)  # back to the plan's defaults
    assert alpha.acknowledged_version == 3 and modules.enabled() - set(modules.OWN) == set()
    deliver("pro", {}, "0", 3)  # plan change: Pro at €0
    assert alpha.acknowledged_version == 4 and modules.enabled() - set(modules.OWN) == set(plans.MODULES)
    assert ClinicPackage.objects.get().monthly_price_eur == Decimal("0.00")

    beta.refresh_from_db()
    assert beta.package_pending and beta.acknowledged_version == 0 and beta.sync_attempts >= 1
    assert decrypt(alpha.token_encrypted) != decrypt(beta.token_encrypted)  # each copy has its own key


def test_pilot_001_pro_at_zero_with_every_module_keeps_every_row(django_user_model, tmp_path):
    from apps.core.views_settings import own_plan
    from apps.finance.models import Expense, Payment
    from apps.people.models import FollowUp, Person
    from apps.people.services import make_patient

    person = Person.objects.create(first_name="Pilot", last_name="Sintetik")
    make_patient(person)
    Payment.objects.create(person=person, amount=Decimal("100.00"), currency="EUR")
    Expense.objects.create(person=person, category="flight", amount=Decimal("90.00"), currency="EUR")
    FollowUp.objects.create(person=person, due_on=timezone.localdate(), reason="Kontroll")
    before = tmp_path / "before.json"
    out = io.StringIO()
    call_command("kartela_snapshot", stdout=out)
    before.write_text(out.getvalue(), encoding="utf-8")

    plans.receive({"plan": "pro", "config_version": 1, "module_overrides": {}, "monthly_price_eur": Decimal("0")})

    out = io.StringIO()
    call_command("kartela_snapshot", compare=str(before), stdout=out)
    assert out.getvalue().strip() == "Same rows in every table."
    assert modules.enabled() - set(modules.OWN) == set(plans.MODULES)
    owner = django_user_model.objects.create_superuser("owner", password="x" * 12)
    staff = django_user_model.objects.create_user("reception", password="x" * 12)
    card = own_plan(owner)
    assert (card["plan"], card["price"], len(card["modules"])) == ("Pro", Decimal("0.00"), len(plans.MODULES) - 1)  # no analytics
    assert own_plan(staff) is None  # Staff never see the price


def test_google_keeps_existing_trips_when_travel_is_off(monkeypatch):
    from apps.core.secrets import encrypt
    from apps.finance.models import Expense
    from apps.gcal import services as gcal
    from apps.gcal.models import GoogleConnection, GoogleEvent
    from apps.people.models import Person

    calls = []

    def request(method, url, token, body=None):
        calls.append(method)
        return {"id": f"g{len(calls)}"}

    monkeypatch.setattr(gcal.google, "access_token", lambda *a: "synthetic-token")
    monkeypatch.setattr(gcal.google, "request", request)
    GoogleConnection.objects.create(pk=1, refresh_token_encrypted=encrypt("synthetic"), calendar_id="synthetic")
    person = Person.objects.create(first_name="Trip")
    Expense.objects.create(person=person, category="transfer", amount=Decimal("25"), currency="EUR",
                           starts_at=timezone.now() + timedelta(days=2))
    plans.receive({"plan": "pro", "config_version": 1, "module_overrides": {}, "monthly_price_eur": None})
    gcal.sync()
    assert calls == ["POST"] and GoogleEvent.objects.filter(key__startswith="travel:").count() == 1

    plans.receive({"plan": "klinika", "config_version": 2, "module_overrides": {}, "monthly_price_eur": None})
    calls.clear()
    gcal.sync()
    assert "DELETE" not in calls and GoogleEvent.objects.filter(key__startswith="travel:").count() == 1

    plans.receive({"plan": "pro", "config_version": 3, "module_overrides": {}, "monthly_price_eur": None})
    calls.clear()
    gcal.sync()
    assert calls == [] and GoogleEvent.objects.count() == 1  # back on: same event, nothing doubled


def test_a_meta_lead_from_the_gap_is_flagged_once_and_never_doubled():
    from apps.marketing.services import import_lead
    from apps.people.models import FollowUp, Lead

    plans.receive({"plan": "pro", "config_version": 1, "module_overrides": {}, "monthly_price_eur": None})
    plans.receive({"plan": "klinika", "config_version": 2, "module_overrides": {}, "monthly_price_eur": None})
    plans.receive({"plan": "pro", "config_version": 3, "module_overrides": {}, "monthly_price_eur": None})
    changes = ClinicPackage.objects.get().module_changes["meta"]
    assert changes["off_at"] <= changes["on_at"]  # the moments were recorded

    now = timezone.now()
    row = ClinicPackage.objects.get()
    row.module_changes = {"meta": {"off_at": (now - timedelta(days=3)).isoformat(),
                                   "on_at": (now - timedelta(hours=1)).isoformat()}}
    row.save()

    def lead(meta_id, when):
        stamp = when.astimezone(dt_timezone.utc).strftime("%Y-%m-%dT%H:%M:%S+0000")
        return import_lead({"id": meta_id, "created_time": stamp,
                            "field_data": [{"name": "full_name", "values": [f"Synthetic {meta_id}"]}]})

    gap, _ = lead("7001", now - timedelta(days=2))
    fresh, _ = lead("7002", now)
    lead("7001", now - timedelta(days=2))  # the same lead again: never imported twice
    assert Lead.all_objects.filter(external_id="meta:7001").count() == 1
    flagged = FollowUp.objects.filter(rule_key__startswith="meta-missed:")
    assert list(flagged.values_list("rule_key", flat=True)) == [f"meta-missed:{gap.pk}"]
    assert isinstance(datetime.fromisoformat(changes["on_at"]), datetime) and json.dumps(changes)
