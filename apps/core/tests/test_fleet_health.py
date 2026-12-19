"""A2 (ID10): each copy reports health facts; the panel shows them, or the last known ones with their time."""

from datetime import timedelta

import pytest
from django.core.cache import cache
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from apps.backups.models import BackupRun, RestoreTest
from apps.core import control

from .test_control import KEY, _route_to_test_client, bearer, operator  # noqa: F401 - the operator fixture

pytestmark = pytest.mark.django_db


def _history():
    now = timezone.now()
    BackupRun.objects.create(kind="daily", status="ok", finished_at=now - timedelta(hours=3))
    BackupRun.objects.create(kind="daily", status="failed")
    old = BackupRun.objects.create(kind="daily", status="failed")
    old.started_at = now - timedelta(days=8)
    old.save()
    RestoreTest.objects.create(status="ok", finished_at=now - timedelta(days=2))
    cache.set(f"worker-heartbeat:{control.installation_id()}", (now - timedelta(minutes=3)).isoformat())


@override_settings(KARTELA_CONTROL_KEY=KEY)
def test_the_status_carries_health_facts(client, monkeypatch):
    monkeypatch.setenv("SOURCE_COMMIT", "abcdef1234567")
    _history()
    data = client.get(reverse("core:control_status"), **bearer()).json()
    assert data["version"] == "abcdef1"
    assert 180 <= data["worker_age_seconds"] < 240
    assert data["last_restore_ok"] is True and data["last_restore_test"]
    assert data["failed_backups_7d"] == 1 and data["last_backup"]


@override_settings(KARTELA_CONTROL_KEY=KEY, KARTELA_OPERATOR=True, PAID_UNTIL=None)
def test_the_panel_shows_health_then_the_last_known_values(client, operator, monkeypatch):  # noqa: F811
    _route_to_test_client(monkeypatch)
    _history()
    clinic = control.add_clinic("Smile Dental", "https://smile.kartela.al", KEY)
    clinic.installation_id = control.installation_id()
    clinic.save()
    page = reverse("core:clinics")
    html = client.get(page).content.decode()
    assert "Restore test" in html and "last known at" not in html
    clinic.refresh_from_db()
    assert clinic.last_health["failed_backups_7d"] == 1 and clinic.last_health["last_restore_ok"] is True

    def silent(*args, **kwargs):
        raise control.ControlError("no answer (test)")

    monkeypatch.setattr(control, "_call", silent)
    html = client.get(page).content.decode()
    assert "No answer from this copy" in html and "last known at" in html
    assert 'Failed backups in 7 days: <span class="ops-bad">1</span>' in html  # the stored value, never a zero

    never = control.add_clinic("Never answered", "https://never.kartela.al", KEY)
    section = client.get(page).content.decode().split("Never answered")[1].split("</section>")[0]
    assert "Restore test" not in section and never.last_health == {}
