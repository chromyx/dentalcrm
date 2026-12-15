from urllib.parse import urlsplit

import pytest
from django.urls import reverse

from apps.core.models import ClinicSettings
from apps.visits import pdf, report_link, services
from .test_visits import legacy_visits, michele, person, logged_in  # noqa: F401

pytestmark = pytest.mark.django_db


def test_actual_visits_button_and_patient_access(client, logged_in, person, settings):
    settings.DREAM_PREVENTIV = True
    settings.KARTELA_PUBLIC_ORIGIN = "https://dream.example.invalid"
    clinic = ClinicSettings.get()
    clinic.name = "DREAM DENTAL CLINIC"
    clinic.save()
    visit, other = legacy_visits(michele(person))
    assert not report_link.link(other, "it")
    services.mark_done(visit)
    visit.refresh_from_db()
    path = reverse("visits:pdf", args=[visit.pk])
    assert path == f"/visits/{visit.pk}/pdf/"
    assert logged_in.get(path).content.startswith(b"%PDF")
    html = pdf.render_html(visit, "it")
    assert all(t in html for t in ["Kartela", "K31629026K", "Enkeleda Jemin", "Apri la visita", "Trattamenti eseguiti"])
    url = urlsplit(report_link.link(visit, "it")["visit_url"]).path
    client.logout()
    assert client.get(path).status_code == 302
    assert client.get(url).content.startswith(b"%PDF")
    assert client.get(url[:-8]+"bad/").status_code == 404
    visit.items.update(name="Updated")
    assert client.get(url).status_code == 404
    settings.KARTELA_PUBLIC_ORIGIN = ""
    assert not report_link.link(visit, "it")
