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


@override_settings(KARTELA_CONTROL_KEY=KEY, PAID_UNTIL=None, PAID_GRACE_DAYS=14)
def test_the_date_set_from_outside_wins_over_the_hosting_variable(client):
    today = date(2027, 3, 10)
    answer = client.post(reverse("core:control_paid_until"), {"paid_until": "2027-03-31"}, **bearer())
    assert answer.json() == {"paid_until": "2027-03-31"}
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


@override_settings(KARTELA_CONTROL_KEY=KEY, PAID_UNTIL=None)
def test_the_control_page_only_on_the_operators_copy_for_its_owner(client, django_user_model, monkeypatch):
    owner = django_user_model.objects.create_superuser("owner", password="x" * 12)
    admin = django_user_model.objects.create_user("admin", password="x" * 12, is_staff=True)
    page = reverse("core:clinics")
    client.force_login(owner)
    assert client.get(page).status_code == 404  # not the operator's copy
    assert "Kartela clinics" not in client.get(reverse("core:settings")).content.decode()
    with override_settings(KARTELA_OPERATOR=True):
        assert "Kartela clinics" in client.get(reverse("core:settings")).content.decode()
        client.force_login(admin)
        assert client.get(page).status_code == 404
        client.force_login(owner)
        assert client.get(page).status_code == 200


@override_settings(KARTELA_CONTROL_KEY=KEY, KARTELA_OPERATOR=True, PAID_UNTIL=None)
def test_add_a_clinic_see_it_and_set_its_date(client, django_user_model, monkeypatch):
    _route_to_test_client(monkeypatch)
    client.force_login(django_user_model.objects.create_superuser("owner", password="x" * 12))
    page = reverse("core:clinics")
    client.post(page, {"name": "Smile Dental", "url": "https://smile.kartela.al/", "key": KEY})
    clinic = ManagedClinic.objects.get()
    assert clinic.url == "https://smile.kartela.al" and KEY not in clinic.token_encrypted
    entry = AuditLog.objects.filter(object_repr="Smile Dental").get()
    assert KEY not in json.dumps(entry.changes) and clinic.token_encrypted not in json.dumps(entry.changes)

    html = client.get(page).content.decode()
    assert "Smile Dental" in html and "Last 4 weeks" in html and "never paused" in html

    answer = client.post(reverse("core:clinic_paid_until", args=[clinic.pk]), {"paid_until": "2027-02-28"}, follow=True)
    assert "paid until 28.02.2027" in answer.content.decode()
    assert Subscription.objects.get().paid_until == date(2027, 2, 28)  # the "other" copy is this test site
    assert "Paid until 28.02.2027" in client.get(page).content.decode()

    client.post(reverse("core:clinic_archive", args=[clinic.pk]))
    assert ManagedClinic.objects.get().archived_at and "No other clinic yet" in client.get(page).content.decode()


@override_settings(KARTELA_OPERATOR=True, KARTELA_CONTROL_KEY="")
def test_a_copy_that_does_not_answer_is_shown_red_and_keeps_its_date(client, django_user_model, monkeypatch):
    _route_to_test_client(monkeypatch)  # the copy has no key set: it answers "not found"
    client.force_login(django_user_model.objects.create_superuser("owner", password="x" * 12))
    clinic = control.add_clinic("Smile Dental", "https://smile.kartela.al", KEY)
    assert "wrong key or address" in client.get(reverse("core:clinics")).content.decode()
    answer = client.post(reverse("core:clinic_paid_until", args=[clinic.pk]), {"paid_until": "2027-02-28"}, follow=True)
    assert "did not take the date" in answer.content.decode()
    assert not Subscription.objects.exists()
    client.post(reverse("core:clinics"), {"name": "No address", "url": "smile", "key": KEY})
    assert ManagedClinic.objects.count() == 1


@override_settings(KARTELA_OPERATOR=True, KARTELA_CONTROL_KEY="", PAID_UNTIL=None)
def test_the_operators_own_copy_is_on_the_page_without_a_key(client, django_user_model):
    client.force_login(django_user_model.objects.create_superuser("owner", password="x" * 12))
    html = client.get(reverse("core:clinics")).content.decode()
    assert "This copy" in html and "never paused" in html and "No other clinic yet" in html
    client.post(reverse("core:own_paid_until"), {"paid_until": "2027-05-31"})
    assert Subscription.objects.get().paid_until == date(2027, 5, 31)
    assert "Paid until 31.05.2027" in client.get(reverse("core:clinics")).content.decode()
