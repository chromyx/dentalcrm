"""Working together: who else is on a record, no silent overwrite, and the 30-minute logout."""

import pytest
from django.conf import settings
from django.urls import reverse

from apps.people.models import Person

pytestmark = pytest.mark.django_db


@pytest.fixture
def two(client, django_user_model):
    from django.test import Client

    anna = django_user_model.objects.create_user("anna", password="x" * 12, first_name="Anna")
    marco = django_user_model.objects.create_user("marco", password="x" * 12, first_name="Marco")
    client.force_login(anna)
    other = Client()
    other.force_login(marco)
    return client, other


def test_session_ends_after_30_minutes_without_use():
    assert settings.SESSION_COOKIE_AGE == 30 * 60 and settings.SESSION_SAVE_EVERY_REQUEST


def test_each_sees_the_other_on_the_same_patient(two):
    anna, marco = two
    assert anna.post(reverse("core:alive"), {"spot": "person:1"}).json() == {"others": []}
    assert marco.post(reverse("core:alive"), {"spot": "person:1"}).json() == {"others": ["Anna"]}
    assert anna.post(reverse("core:alive"), {"spot": "person:1"}).json() == {"others": ["Marco"]}
    assert anna.post(reverse("core:alive"), {"spot": "person:2"}).json() == {"others": []}


def test_a_save_never_overwrites_what_someone_saved_meanwhile(two):
    anna, marco = two
    person = Person.objects.create(first_name="Rosa", last_name="M", phone="+393331112233")
    url = reverse("people:edit", args=[person.pk])
    seen = anna.get(url).context["seen_version"]  # Anna opens the form
    data = {"first_name": "Rosa", "last_name": "M", "phone": "+393331112233", "preferred_language": "it"}
    marco_seen = marco.get(url).context["seen_version"]
    assert marco.post(url, {**data, "first_name": "Rosanna", "seen_version": marco_seen}).status_code == 302
    r = anna.post(url, {**data, "last_name": "Marzano", "seen_version": seen})  # Anna saves later
    assert r.status_code == 200 and "after you opened it" in r.content.decode()
    person.refresh_from_db()
    assert (person.first_name, person.last_name) == ("Rosanna", "M")  # Marco's change kept, nothing overwritten
    again = r.context["seen_version"]
    assert anna.post(url, {**data, "first_name": "Rosanna", "last_name": "Marzano", "seen_version": again}).status_code == 302


def test_an_expired_login_form_starts_again_instead_of_an_error(client):
    from django.test import Client

    strict = Client(enforce_csrf_checks=True)
    r = strict.post(reverse("accounts:login"), {"username": "x", "password": "y"})
    assert r.status_code == 302 and r.url == reverse("accounts:login")
    assert "no-store" in client.get(reverse("accounts:login"))["Cache-Control"] or "max-age=0" in client.get(reverse("accounts:login"))["Cache-Control"]
