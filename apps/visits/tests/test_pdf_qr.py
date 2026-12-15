import pytest
from django.urls import NoReverseMatch, reverse

from apps.visits import pdf, services
from .test_visits import legacy_visits, michele, person  # noqa: F401

pytestmark = pytest.mark.django_db


def test_a_visit_pdf_never_has_a_patient_qr(person, settings):
    """Owner, 2026-12-15: the QR is on faturas only."""
    settings.QUOTE_QR = True
    settings.KARTELA_PUBLIC_ORIGIN = "https://dream.example.invalid"
    visit, _other = legacy_visits(michele(person))
    services.mark_done(visit)
    assert 'alt="QR"' not in pdf.render_html(visit, "it")
    with pytest.raises(NoReverseMatch):
        reverse("patient_visit", args=["x"])
