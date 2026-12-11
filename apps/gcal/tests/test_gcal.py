"""Google Calendar (D4) against a fake Google: connect, push, change, remove, privacy."""

from datetime import datetime, time, timedelta
from decimal import Decimal

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.finance.models import Expense
from apps.gcal import google, services
from apps.gcal.models import GoogleConnection, GoogleEvent
from apps.people.models import FollowUp, Person
from apps.visits.models import Appointment, Visit

pytestmark = pytest.mark.django_db


class FakeGoogle:
    def __init__(self):
        self.events, self.calls, self.next_id = {}, [], 1

    def request(self, method, url, token=None, form=None, body=None):
        self.calls.append((method, url))
        if url == google.TOKEN_URL:
            if form.get("grant_type") == "authorization_code":
                return {"access_token": "at", "refresh_token": "rt-secret"}
            return {"access_token": "at"}
        if url.endswith("/userinfo"):
            return {"email": "clinic@example.com"}
        if url.endswith("/calendarList"):
            return {"items": [{"id": "primary@x", "summary": "Mine"}]}
        if url.endswith("/calendars") and method == "POST":
            return {"id": "crm-cal@group.calendar.google.com", "summary": body["summary"]}
        if "/events" in url:
            if method == "POST":
                eid = f"e{self.next_id}"
                self.next_id += 1
                self.events[eid] = body
                return {"id": eid}
            eid = url.rsplit("/", 1)[-1]
            if method == "PUT":
                self.events[eid] = body
                return {"id": eid}
            if method == "DELETE":
                self.events.pop(eid, None)
                return {}
        raise google.GoogleError(f"unexpected {method} {url}")


@pytest.fixture
def fake(monkeypatch):
    f = FakeGoogle()
    monkeypatch.setattr(google, "request", f.request)
    return f


@pytest.fixture
def connected(fake):
    services.save_client("client-id.apps.googleusercontent.com", "client-secret")
    services.finish_connect("code", "http://localhost:8000/settings/google/callback/")
    return GoogleConnection.get()


@pytest.fixture
def person():
    return Person.objects.create(first_name="Giulia", last_name="Bianchi")


def test_connect_keeps_keys_encrypted_and_creates_the_calendar(connected):
    assert connected.is_connected and connected.calendar_name == "Kartela"
    assert connected.refresh_token == "rt-secret" and "rt-secret" not in connected.refresh_token_encrypted
    assert "client-secret" not in connected.client_secret_encrypted


def test_reconnect_reuses_the_calendar_made_before_the_rename(fake, monkeypatch):
    """A clinic connected before the program was called Kartela keeps its calendar: no second one is created."""
    real = fake.request

    def with_old_calendar(method, url, token=None, form=None, body=None):
        if url.endswith("/calendarList"):
            return {"items": [{"id": "old@group.calendar.google.com", "summary": "Dream Dental CRM"}]}
        if url.endswith("/calendars") and method == "POST":
            raise AssertionError("a second calendar was created")
        return real(method, url, token, form=form, body=body)

    monkeypatch.setattr(google, "request", with_old_calendar)
    services.save_client("client-id.apps.googleusercontent.com", "client-secret")
    conn = services.finish_connect("code", "http://localhost:8000/settings/google/callback/")
    assert conn.calendar_id == "old@group.calendar.google.com"


def test_sync_adds_changes_and_removes(connected, fake, person):
    today = timezone.localdate()
    visit = Visit.objects.create(person=person, number=1, status="booked", date=today, end_date=today + timedelta(days=2))
    a = Appointment.objects.create(visit=visit, starts_at=timezone.make_aware(datetime.combine(today, time(10))), what="Implants")
    call = FollowUp.objects.create(person=person, kind="video", due_on=today, time=time(18), reason="sister's questions")
    Expense.objects.create(person=person, category="flight", amount=Decimal("90"), direction="arrival",
                           ends_at=timezone.make_aware(datetime.combine(today, time(9))), route="BGY → TIA")
    assert services.sync() == 4 and len(fake.events) == 4
    summaries = sorted(e["summary"] for e in fake.events.values())
    assert any("G.B. · Implants" in s for s in summaries) and not any("Giulia" in s for s in summaries)
    assert not any("sister" in (e.get("description") or "") for e in fake.events.values())  # initials only: no reasons
    assert services.sync() == 0  # nothing changed: nothing sent
    a.starts_at += timedelta(hours=1)
    a.save()
    call.status = "done"
    call.save()
    assert services.sync() == 2 and len(fake.events) == 3  # one moved, one removed
    assert GoogleEvent.objects.count() == 3


def test_full_names_when_chosen(connected, fake, person):
    connected.names = "full"
    connected.save()
    Visit.objects.create(person=person, number=1, status="booked", date=timezone.localdate())
    services.sync()
    assert "Giulia Bianchi" in next(iter(fake.events.values()))["summary"]


def test_problem_is_saved_and_nothing_happens_until_connected(fake, person, monkeypatch):
    assert services.sync() is None
    services.save_client("id", "secret")
    services.finish_connect("code", "http://x/")

    def refused(*a, **k):
        raise google.GoogleError("Token has been expired or revoked.")
    monkeypatch.setattr(google, "request", refused)
    with pytest.raises(google.GoogleError):
        services.sync()
    assert "revoked" in GoogleConnection.get().last_error


def test_settings_page_and_callback_state_check(client, django_user_model, fake):
    client.force_login(django_user_model.objects.create_user("admin2", password="x" * 12, is_staff=True, is_superuser=True))
    client.post(reverse("gcal:page"), {"action": "client", "client_id": "cid", "client_secret": "csecret"})
    page = client.get(reverse("gcal:page")).content.decode()
    assert "/settings/google/callback/" in page and "csecret" not in page
    r = client.post(reverse("gcal:page"), {"action": "connect"})
    assert r.status_code == 302 and r.url.startswith(google.AUTH_URL) and "access_type=offline" in r.url
    state = client.session["gcal_state"]
    bad = client.get(reverse("gcal:callback"), {"state": "wrong", "code": "c"})
    assert bad.status_code == 302 and not GoogleConnection.get().is_connected
    client.post(reverse("gcal:page"), {"action": "connect"})
    state = client.session["gcal_state"]
    client.get(reverse("gcal:callback"), {"state": state, "code": "c"})
    assert GoogleConnection.get().is_connected


def test_calendar_feed_link(client, django_user_model):
    from datetime import date

    from django.urls import reverse

    from apps.gcal.feed import new_token
    from apps.people.models import Person
    from apps.visits.models import Visit

    person = Person.objects.create(first_name="Rosa", last_name="Marzano")
    Visit.objects.create(person=person, number=1, status="booked", date=date.today())
    assert client.get(reverse("gcal:feed", args=["guess"])).status_code == 404  # no link made yet
    token = new_token()
    body = client.get(reverse("gcal:feed", args=[token])).content.decode()
    assert body.startswith("BEGIN:VCALENDAR") and "SUMMARY:🦷 R.M. · Visit 1 (booked)" in body
    assert "Marzano" not in body  # initials only
    assert client.get(reverse("gcal:feed", args=[token[:-1] + "x"])).status_code == 404
    old = token
    new_token()
    assert client.get(reverse("gcal:feed", args=[old])).status_code == 404  # renewing switches the old link off
