import pytest
from django.urls import NoReverseMatch, reverse

from apps.visits import pdf, services
from .test_visits import legacy_visits, logged_in, michele, person  # noqa: F401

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


def test_the_visit_pdf_opens_for_staff_only_and_carries_no_link(client, logged_in, person, settings):
    import io

    from pypdf import PdfReader

    settings.KARTELA_PUBLIC_ORIGIN = "https://dream.example.invalid"
    visit, _other = legacy_visits(michele(person))
    services.mark_done(visit)
    path = reverse("visits:pdf", args=[visit.pk])
    page = PdfReader(io.BytesIO(logged_in.get(path).content)).pages[0]
    assert "Trattamenti eseguiti" in page.extract_text()
    assert not any("dream.example.invalid" in str(a.get_object().get("/A")) for a in page.get("/Annots") or [])
    client.logout()
    assert client.get(path).status_code == 302
    assert client.get("/kartela/v/x/").status_code == 404
