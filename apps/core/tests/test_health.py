"""2.2 (E1): connections on the System check page and the Owner's e-mail when something is red."""

from datetime import timedelta

import pytest
from django.core import mail
from django.core.cache import cache
from django.urls import reverse
from django.utils import timezone

from apps.backups.models import BackupRun
from apps.core.models import ClinicSettings
from apps.core.services import system_check
from apps.gcal.models import GoogleConnection

pytestmark = pytest.mark.django_db


def by_name(results):
    return {r.name: r for r in results}


def test_connections_show_backups_and_only_what_is_set_up():
    checks = by_name(system_check.check_connections())
    assert not checks["Backups"].ok and "Meta" not in checks  # no backup yet; Meta not connected
    BackupRun.objects.create(kind=BackupRun.Kind.DAILY, status=BackupRun.Status.OK, finished_at=timezone.now())
    google = GoogleConnection.get()
    google.refresh_token_encrypted, google.last_sync = "x", timezone.now() - timedelta(hours=1)
    google.last_error, google.last_error_at = "invalid_grant", timezone.now()
    google.save()
    checks = by_name(system_check.check_connections())
    assert checks["Backups"].ok
    assert not checks["Google Calendar"].ok and "invalid_grant" in checks["Google Calendar"].detail
    google.last_sync = timezone.now() + timedelta(minutes=1)  # a later sync worked again
    google.save()
    assert by_name(system_check.check_connections())["Google Calendar"].ok


def test_owner_gets_one_email_a_day_when_something_is_red(django_user_model, monkeypatch):
    cache.clear()
    django_user_model.objects.create_superuser("owner", email="owner@example.com", password="x" * 12)
    # On the worker the ping can't wait for itself (RuntimeError): the e-mail must not report it.
    monkeypatch.setattr(system_check, "check_worker", lambda: system_check.CheckResult("Background worker", False, "x"))
    assert system_check.alert_owner() >= 1  # no backup yet
    assert system_check.alert_owner() == 0  # same day: no second e-mail
    sent = mail.outbox[0]
    assert len(mail.outbox) == 1 and sent.to == ["owner@example.com"] and "Backups" in sent.body
    assert "Background worker" not in sent.body
    clinic = ClinicSettings.get().name
    assert sent.subject.startswith(clinic) and f"Clinic: {clinic}" in sent.body


def test_system_check_page_lists_connections(client, django_user_model):
    client.force_login(django_user_model.objects.create_superuser("owner", password="x" * 12))
    page = client.get(reverse("core:system_check")).content.decode()
    assert "Backups" in page and "Restore test" in page
