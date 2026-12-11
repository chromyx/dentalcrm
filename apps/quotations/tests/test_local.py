"""Preventivi for local (Albanian) patients: Albanian, lek, the lek price list, one price per line (owner, 2026-12-11)."""

from decimal import Decimal

import pytest
from django.urls import reverse

from apps.catalogue.models import Service, TextBlock
from apps.core.models import ExchangeRate
from apps.people.models import Person
from apps.people.services import make_patient
from apps.quotations import pdf, services

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def prices():
    ExchangeRate.objects.create(all_per_eur=D("100"))
    TextBlock.objects.create(title_en="Travel", body_en="Flights are booked by the patient.", default_on=True)
    filling = Service.objects.create(name_en="Filling", name_sq="Mbushje", price=D("60"), price_lek=D("4000"))
    crown = Service.objects.create(name_en="Crown", price=D("49.22"))  # no lek price: 4.922 lek, rounded to 4.900
    return filling, crown


def test_local_preventiv_is_albanian_in_lek(prices):
    filling, crown = prices
    version = services.create_quotation(Person.objects.create(first_name="Gledis"))
    assert (version.language, version.currency, version.show_standard_prices, version.payment_plan) == ("sq", "ALL", False, "none")
    assert not version.texts.exists()  # the library has no Albanian terms yet
    line = services.add_service_line(version, filling, teeth=["16", "21"])
    assert (line.name, line.unit_price, line.standard_price, line.quantity) == ("Mbushje", D("4000"), None, 2)
    assert services.add_service_line(version, crown).unit_price == D("4900")
    html = pdf.render_html(version)
    assert "Ofertë: çmimet mund të ndryshojnë." in html and "4.900" in html

    italian = services.create_quotation(Person.objects.create(first_name="Marco", international=True))
    assert (italian.language, italian.currency, italian.texts.exists()) == ("it", "EUR", True)
    assert services.add_service_line(italian, filling).unit_price == D("60")


def test_staff_make_preventivi_for_every_patient(client, django_user_model, prices):
    client.force_login(django_user_model.objects.create_user("reception", password="x" * 12))
    local, italian = Person.objects.create(first_name="Gledis"), Person.objects.create(first_name="Marco", international=True)
    make_patient(local)
    assert client.post(reverse("quotations:create", args=[local.pk])).status_code == 302
    assert client.post(reverse("quotations:create", args=[italian.pk])).status_code == 302  # a patient is a patient
