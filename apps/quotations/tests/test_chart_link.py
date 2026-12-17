from datetime import timedelta
from urllib.parse import urlsplit

import pytest
from django.utils import timezone

from apps.core.models import ClinicSettings
from apps.quotations import chart_link, pdf, services
from .test_pdf import michele

pytestmark = pytest.mark.django_db


def test_patient_document(client, settings):
    settings.QUOTE_QR = True
    settings.DREAM_PREVENTIV = True
    settings.KARTELA_PUBLIC_ORIGIN = "https://dream.example.invalid"
    v = michele()
    clinic = ClinicSettings.get()
    clinic.name = "DREAM DENTAL CLINIC"
    clinic.save()
    assert not chart_link.context(v, False)
    services.mark_sent(v)
    html = pdf.render_html(v)
    assert "Enkeleda Jemin" in html and "NIPT K31629026K" in html
    assert 'class="chart"' in html and 'Solo staff' not in html
    url = chart_link.context(v, False)["chart_url"]
    assert "Michele" not in url and "Fortuno" not in url
    path = urlsplit(url).path
    response = client.get(path)
    assert response.status_code == 200 and response["Cache-Control"] == "private, no-store"
    assert b"".join(response.streaming_content) == v.pdf.open("rb").read()
    assert client.get(path[:-12] + "broken/").status_code == 404
    v.status = "replaced"
    v.save(update_fields=["status"])
    assert client.get(path).status_code == 404
    v.status = "sent"
    v.valid_until = timezone.localdate() - timedelta(days=1)
    v.save(update_fields=["status", "valid_until"])
    assert client.get(path).status_code == 404
    clinic.name = "Other clinic"
    clinic.save()
    assert "K31629026K" not in pdf.render_html(v)


def test_off_unless_the_clinic_switches_it_on(client, settings):
    settings.KARTELA_PUBLIC_ORIGIN = "https://dream.example.invalid"
    settings.QUOTE_QR = True
    v = michele()
    services.mark_sent(v)
    path = urlsplit(chart_link.context(v, False)["chart_url"]).path
    stored = v.pdf.open("rb").read()
    settings.QUOTE_QR = False  # switching it off also closes links already printed
    assert not chart_link.context(v, False) and 'class="chart"' not in pdf.render_html(v)
    assert client.get(path).status_code == 404
    assert v.pdf.open("rb").read() == stored  # a PDF already sent stays as it was sent


def test_no_qr_by_default(settings):
    from django.conf import settings as real

    assert real.QUOTE_QR is False
    settings.KARTELA_PUBLIC_ORIGIN = "https://dream.example.invalid"
    v = michele()
    services.mark_sent(v)
    assert not chart_link.context(v, False) and 'class="chart"' not in pdf.render_html(v)


def test_no_domain(settings):
    settings.QUOTE_QR = True
    settings.KARTELA_PUBLIC_ORIGIN = ""
    v = michele()
    services.mark_sent(v)
    assert not chart_link.context(v, False)
