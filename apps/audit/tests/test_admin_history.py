"""Settings → History: Admins see what staff did (owner, 2026-12-11), never the Owner's own people."""

import pytest
from django.urls import reverse

from apps.people.models import Person

pytestmark = pytest.mark.django_db


def test_admin_sees_staff_changes_but_not_owner_only_people(client, django_user_model):
    staff = django_user_model.objects.create_user("reception", password="x" * 12)
    client.force_login(staff)
    client.post(reverse("people:patient_create"), {"first_name": "Besa", "last_name": "Historia", "preferred_language": "it"})
    Person.objects.create(first_name="Secret", last_name="Older", owner_only=True)
    client.force_login(django_user_model.objects.create_user("coord", password="x" * 12, is_staff=True))
    page = client.get(reverse("audit:history")).content.decode()
    assert "Besa Historia" in page and "Older" not in page
    mine = client.get(reverse("audit:history"), {"who": "reception"}).content.decode()
    assert "Besa Historia" in mine
