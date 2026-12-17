"""5.2 and 5.3: every copy answers Kartela's control page with its key; the page sets paid-until without a Redeploy."""

import io
import json
import urllib.error
from datetime import date, timedelta

import pytest
from django.test import Client, override_settings
from django.urls import reverse
from django.utils import timezone

from apps.audit.models import AuditLog
from apps.core import control
from apps.core.models import ManagedClinic, Subscription
from apps.core.subscription import status
from apps.people.models import Person

pytestmark = pytest.mark.django_db
KEY = "k" * 43


def bearer(key=KEY):
    return {"HTTP_AUTHORIZATION": f"Bearer {key}"}


def test_the_calls_answer_only_with_the_key(client):
    url = reverse("core:control_status")
    with override_settings(KARTELA_CONTROL_KEY=""):
        assert client.get(url, **bearer("")).status_code == 404  # no key set: no control from outside
    with override_settings(KARTELA_CONTROL_KEY=KEY):
        assert client.get(url).status_code == 404
        assert client.get(url, **bearer("wrong")).status_code == 404
        assert client.post(reverse("core:control_paid_until"), {"paid_until": "2030-01-01"}, **bearer("wrong")).status_code == 404
        answer = client.get(url, **bearer())
    assert answer.status_code == 200 and answer["Cache-Control"] == "no-store"
    data = answer.json()
    assert data["paid_until"] is None and len(data["weeks"]) == 4 and isinstance(data["checks"], list)
    assert not Subscription.objects.exists()


@override_settings(KARTELA_CONTROL_KEY=KEY)
def test_clinic_workload_counts_are_aggregate(client):
    from apps.clinic.models import Doctor, DoctorRequest, Message, ScanIntake
    from apps.visits.models import Appointment, Visit

    now = timezone.now()
    doctor = Doctor.objects.create(name="Fictional Doctor")
    for sample in (True, False):
        person = Person.objects.create(first_name="Fictional Patient", is_sample=sample)
        visit = Visit.objects.create(person=person, doctor=doctor)
        Appointment.objects.create(visit=visit, starts_at=now + timedelta(days=1))
        Appointment.objects.create(visit=visit, starts_at=now + timedelta(days=8))
        DoctorRequest.objects.create(person=person, doctor=doctor, starts_at=now + timedelta(days=2),
                                     duration_minutes=30, notes="private clinical note")
        Message.objects.create(person=person, key=str(person.pk), due_at=now, expires_at=now, status="failed")
    ScanIntake.objects.create(message_id="test-scan", subject="private scan", status="review")
    report = client.get(reverse("core:control_status"), **bearer())
    assert report.json()["operations"] == dict(appointments_next_7d=1, doctor_requests=1, scan_reviews=1, message_problems=1)
    for private in (b"Fictional Patient", b"Fictional Doctor", b"private clinical note", b"private scan"):
        assert private not in report.content


@pytest.mark.parametrize("response", ["missing", "stale", "other", "valid"])
@override_settings(KARTELA_OPERATOR=True)
def test_workload_display_needs_fresh_clinic_counts(client, operator, monkeypatch, response):
    clinic = ManagedClinic(name="Demo Clinic", installation_id="one", pk=8)
    moment = timezone.now() - timedelta(days=1 if response == "stale" else 0)
    raw = {"now": moment.isoformat(), "installation_id": "two" if response == "other" else "one"}
    if response != "missing":
        raw["operations"] = dict(appointments_next_7d=13, doctor_requests=0, scan_reviews=0, message_problems=0)
    monkeypatch.setattr(control, "overview", lambda: [(clinic, control.decorate(raw))])
    content = client.get(reverse("core:clinics")).content.decode()
    assert ("Appointments in the next 7 days: 13" in content) == (response == "valid")
    assert "Everything is running." not in content
    assert "0 new files" not in content


@override_settings(KARTELA_CONTROL_KEY=KEY, PAID_UNTIL=None, PAID_GRACE_DAYS=14)
def test_the_date_set_from_outside_wins_over_the_hosting_variable(client):
    today = date(2027, 3, 10)
    answer = client.post(reverse("core:control_paid_until"), {"paid_until": "2027-03-31"}, **bearer())
    assert answer.json() == {"paid_until": "2027-03-31", "trial_until": None}
    assert status(today) == (None, None) and status(date(2027, 3, 25)) == ("due", date(2027, 3, 31))
    assert AuditLog.objects.filter(user_label="system", object_repr="paid until 2027-03-31").exists()
    with override_settings(PAID_UNTIL=date(2026, 1, 1)):
        assert status(date(2027, 4, 15))[0] == "paused"  # the stored date counts, not the old variable
        client.post(reverse("core:control_paid_until"), {"paid_until": ""}, **bearer())  # cleared: the variable again
        assert control.paid_until() == date(2026, 1, 1)
    assert client.post(reverse("core:control_paid_until"), {"paid_until": "31.03.2027"}, **bearer()).status_code == 400


@override_settings(KARTELA_CONTROL_KEY=KEY, PAID_UNTIL=None, PAID_GRACE_DAYS=14)
def test_a_paused_copy_is_switched_on_again_from_the_control_page(client, django_user_model):
    Subscription.objects.create(paid_until=timezone.localdate() - timedelta(days=30))
    owner = django_user_model.objects.create_superuser("owner", password="x" * 12)
    client.force_login(owner)
    client.post(reverse("people:patient_create"), {"first_name": "Nuk", "last_name": "Ruhet"})
    assert not Person.objects.filter(first_name="Nuk").exists()
    paid = (timezone.localdate() + timedelta(days=31)).isoformat()
    assert Client().post(reverse("core:control_paid_until"), {"paid_until": paid}, **bearer()).status_code == 200
    assert status()[0] is None


def _route_to_test_client(monkeypatch):
    """The control page's HTTP calls go to this test site instead of the network."""
    def fake_urlopen(request, timeout=None):
        assert request.full_url.startswith("https://smile.kartela.al/")
        path = request.full_url.removeprefix("https://smile.kartela.al")
        headers = {"HTTP_AUTHORIZATION": request.get_header("Authorization")}
        with override_settings(KARTELA_OPERATOR=False, KARTELA_OPERATOR_ID=0):
            return respond(request, path, headers)

    def respond(request, path, headers):
        if request.data is not None:
            answer = Client().post(path, request.data.decode(), content_type="application/x-www-form-urlencoded", **headers)
        else:
            answer = Client().get(path, **headers)
        if answer.status_code != 200:
            raise urllib.error.HTTPError(request.full_url, answer.status_code, "", {}, io.BytesIO())
        return io.BytesIO(answer.content)

    monkeypatch.setattr(control.urllib.request, "urlopen", fake_urlopen)
    # one after the other: the "other copy" (this test site) must see the test's data, which a new thread would not
    monkeypatch.setattr(control, "ThreadPoolExecutor", SameThread)


class SameThread:
    def __init__(self, max_workers=None):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def map(self, fn, items):
        return map(fn, items)


@pytest.fixture
def operator(client, django_user_model, settings):
    user = django_user_model.objects.create_user("platform")
    settings.KARTELA_OPERATOR_ID = user.pk
    client.force_login(user)
    return user


def test_platform_boundary(client, django_user_model, operator, settings):
    page = reverse("core:clinics")
    assert client.get(page).status_code == 404
    assert client.get(reverse("people:search")).status_code == 404
    settings.KARTELA_OPERATOR = True
    assert client.get(page).status_code == 200
    assert client.get(reverse("core:control_status"), **bearer()).status_code == 404
    assert client.get(reverse("clinic:home")).url == page
    for path in ["/money/", reverse("people:search"), reverse("accounts:users"), reverse("core:settings")]:
        assert client.get(path).status_code == 404
    for role in ("owner", "admin", "staff"):
        user = django_user_model.objects.create_user(role, is_staff=role != "staff", is_superuser=role == "owner")
        client.force_login(user)
        assert client.get(page).status_code == client.post(page).status_code == 404
    settings.KARTELA_OPERATOR_ID = user.pk
    user.is_staff = True
    user.save()
    assert client.get(page).status_code == 404


@override_settings(KARTELA_CONTROL_KEY=KEY, KARTELA_OPERATOR=True, PAID_UNTIL=None)
def test_add_a_clinic_see_it_and_set_its_date(client, operator, monkeypatch):
    _route_to_test_client(monkeypatch)
    page = reverse("core:clinics")
    from .test_p2f import NEW
    client.post(reverse("core:clinic_new"), {**NEW, "name": "Smile Dental", "slug": "smile", "domain": "https://smile.kartela.al/",
                                              "control_key": KEY, "plan": "pro", "free_until": ""})
    clinic = ManagedClinic.objects.get()
    assert clinic.url == "https://smile.kartela.al" and KEY not in clinic.token_encrypted
    entry = AuditLog.objects.filter(object_repr="Smile Dental").get()
    assert KEY not in json.dumps(entry.changes) and clinic.token_encrypted not in json.dumps(entry.changes)

    assert "Smile Dental" in client.get(page, {"q": "sMiLe"}).content.decode()
    assert "Smile Dental" not in client.get(page, {"q": "absent"}).content.decode()
    html = client.get(page).content.decode()
    assert "Pending confirmation" in html and "This copy" not in html
    assert "Smile Dental" in html and "Last 4 weeks" in html and "never paused" in html

    day = timezone.localdate() + timedelta(days=60)
    answer = client.post(reverse("core:clinic_billing", args=[clinic.pk]), {"action": "paid", "paid_until": str(day)}, follow=True)
    assert f"paid until {day:%d.%m.%Y}" in answer.content.decode()
    assert Subscription.objects.get().paid_until == day  # the "other" copy is this test site
    assert f"Paid until {day:%d.%m.%Y}" in client.get(page).content.decode()

    client.post(reverse("core:clinic_archive", args=[clinic.pk]))
    client.get(page)  # shows the "archived" message once
    assert ManagedClinic.objects.get().archived_at and "Smile Dental" not in client.get(page).content.decode()


@override_settings(KARTELA_OPERATOR=True, KARTELA_CONTROL_KEY="")
def test_a_copy_that_does_not_answer_is_shown_red_and_keeps_its_date(client, operator, monkeypatch):
    _route_to_test_client(monkeypatch)  # the copy has no key set: it answers "not found"
    clinic = control.add_clinic("Smile Dental", "https://smile.kartela.al", KEY)
    assert "wrong key or address" in client.get(reverse("core:clinics")).content.decode()
    day = timezone.localdate() + timedelta(days=60)
    answer = client.post(reverse("core:clinic_billing", args=[clinic.pk]), {"action": "paid", "paid_until": str(day)}, follow=True)
    assert "did not confirm, nothing changed" in answer.content.decode()
    assert not Subscription.objects.exists()
    client.post(reverse("core:clinics"), {"name": "No address", "url": "smile", "key": KEY})  # the old Add form is gone
    assert ManagedClinic.objects.count() == 1


@override_settings(KARTELA_OPERATOR=True, KARTELA_CONTROL_KEY=KEY, KARTELA_PLAN="pro", KARTELA_CONFIG_VERSION=2)
def test_inventory_confirmation(client, operator, monkeypatch, settings):
    from apps.backups.models import BackupRun

    _route_to_test_client(monkeypatch)
    BackupRun.objects.create(status="ok", finished_at=timezone.now())
    BackupRun.objects.create(status="failed", finished_at=timezone.now())
    clinic = control.add_clinic("Smile", "https://smile.kartela.al", KEY, "pro")
    assert not control.fetch(clinic)["applied"]
    settings.KARTELA_CONFIG_VERSION = 1
    report = control.fetch(clinic)
    assert report["applied"] and report["last_backup"] == BackupRun.objects.get(status="ok").finished_at.isoformat()
    settings.KARTELA_PLAN = "klinika"
    assert not control.fetch(clinic)["applied"]
    assert client.post("/settings/clinics/own/paid-until/", {"paid_until": "2027-05-31"}).status_code == 404
    assert not Subscription.objects.exists()


@override_settings(KARTELA_OPERATOR=True)
def test_two_clinics_have_independent_status_and_keys(client, operator, monkeypatch):
    _route_to_test_client(monkeypatch)
    one = control.add_clinic("Alpha", "https://alpha.example.org", "first", "klinika")
    two = control.add_clinic("Beta", "https://beta.example.org", "second", "pro")

    def answer(request, timeout):
        assert "Authorization" not in request.headers  # never forwarded on redirects
        if request.host == "alpha.example.org":
            assert request.get_header("Authorization") == "Bearer first"
            return io.BytesIO(b'{"paid_until":"bad date"}')
        assert request.host == "beta.example.org" and request.get_header("Authorization") == "Bearer second"
        return io.BytesIO(b'{"plan":"pro","config_version":1,"paid_until":"2028-01-31"}')

    monkeypatch.setattr(control.urllib.request, "urlopen", answer)
    rows = dict(control.overview())
    assert rows[one]["error"] and rows[two]["applied"]
    assert rows[two]["paid_until"] == date(2028, 1, 31)
    assert client.get(reverse("core:clinics")).status_code == 200


@override_settings(KARTELA_OPERATOR=True)
def test_an_offline_clinic_shows_when_it_last_answered_and_no_old_numbers(client, operator, monkeypatch):
    clinic = control.add_clinic("Smile", "https://smile.kartela.al", KEY)
    clinic.installation_id = "one"
    clinic.save()
    url, report = reverse("core:clinics"), {"now": timezone.now().isoformat(), "installation_id": "one", "operations": dict(
        appointments_next_7d=13, doctor_requests=0, scan_reviews=0, message_problems=0)}
    down = {"error": "no answer"}
    for answer, seen in ((down, False), ({**report, "installation_id": "two"}, False), (report, True), (down, True)):
        monkeypatch.setattr(control, "fetch", lambda c, answer=answer: dict(answer) if "error" in answer else control.decorate(dict(answer)))
        page = client.get(url).content.decode()
        clinic.refresh_from_db()
        assert bool(clinic.last_answer_at) == seen
    assert "Last answer" in page and "· 13" not in page


@override_settings(KARTELA_CONTROL_KEY=KEY, KARTELA_OPERATOR=True)
def test_confirmed_clinic_change_checks_destination_twice(client, operator, monkeypatch):
    _route_to_test_client(monkeypatch)
    clinic = control.add_clinic("Smile", "https://smile.kartela.al", KEY)
    clinic.installation_id = control.installation_id()
    urlopen = control.urllib.request.urlopen

    def switch_on_post(request, timeout):
        if request.data is not None:
            monkeypatch.setattr(control, "installation_id", lambda: "other-copy")
        return urlopen(request, timeout)

    monkeypatch.setattr(control.urllib.request, "urlopen", switch_on_post)
    with pytest.raises(control.ControlError, match="installation changed"):
        control.push_paid_until(clinic, date(2028, 1, 1))
    assert not Subscription.objects.exists()
