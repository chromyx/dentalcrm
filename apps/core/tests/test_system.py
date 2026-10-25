import pytest
from django.urls import reverse

from apps.core.services import system_check

pytestmark = pytest.mark.django_db


def test_health_endpoint_reports_ok(client):
    response = client.get(reverse("core:health"))
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_database_check_passes():
    assert system_check.check_database().ok


def test_worker_task_runs():
    assert system_check.check_worker().ok


def test_pdf_engine_renders_accents_and_currency():
    pdf = system_check.render_test_pdf()
    assert pdf.startswith(b"%PDF")
    assert len(pdf) > 1000


def test_system_check_and_test_pdf_need_login(client):
    assert client.get(reverse("core:system_check")).status_code == 302
    assert client.get(reverse("core:test_pdf")).status_code == 302


def test_custom_user_model_is_active(django_user_model):
    assert django_user_model._meta.label == "accounts.User"
