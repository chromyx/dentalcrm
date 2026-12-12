"""3.6: reminder before the paid-until date, warning in the grace period, then a paused copy that can still be read."""

from datetime import date, timedelta

import pytest
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from apps.core.subscription import status
from apps.people.models import Person

pytestmark = pytest.mark.django_db
TODAY = date(2027, 3, 10)


def test_status_through_the_month():
    with override_settings(PAID_UNTIL=None):
        assert status(TODAY) == (None, None)
    with override_settings(PAID_UNTIL=date(2027, 3, 31), PAID_GRACE_DAYS=14):
        assert status(TODAY) == (None, None)
        assert status(date(2027, 3, 25)) == ("due", date(2027, 3, 31))
        assert status(date(2027, 4, 5)) == ("overdue", date(2027, 4, 14))
        assert status(date(2027, 4, 15))[0] == "paused"


def test_a_paused_copy_reads_and_logs_out_but_saves_nothing(client, django_user_model):
    owner = django_user_model.objects.create_superuser("owner", password="x" * 12)
    client.force_login(owner)
    with override_settings(PAID_UNTIL=timezone.localdate() - timedelta(days=30), PAID_GRACE_DAYS=14):
        page = client.get(reverse("people:patient_list"))
        assert page.status_code == 200 and "paused" in page.content.decode()
        client.post(reverse("people:patient_create"), {"first_name": "Nuk", "last_name": "Ruhet"})
        assert not Person.objects.filter(first_name="Nuk").exists()
        assert client.post(reverse("accounts:logout")).status_code == 302
