"""Extra costs on a preventiv (travel, hotel...): added to the total, never discounted, kept through versions."""

from decimal import Decimal

import pytest
from django.urls import reverse

from apps.catalogue.models import Service
from apps.core.models import ExchangeRate
from apps.people.models import Person
from apps.quotations import pdf, services
from apps.quotations import totals as calc
from apps.quotations.models import QuotationExtra

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def version():
    version = services.create_quotation(Person.objects.create(first_name="Michele", last_name="Fortuno"))
    services.add_service_line(version, Service.objects.get(name_en="Premium titanium dental implant + abutment"), 4, visit_no=1)
    services.add_service_line(version, Service.objects.get(name_en="Metal-ceramic crown"), 11, visit_no=2)
    return version


def test_extras_are_added_after_the_discount_and_not_split_over_visits(version):
    version.discount_type, version.discount_value = "percent", D("10")
    version.payment_plan = "by_visit"  # this test is about paying per visit
    version.save()
    QuotationExtra.objects.create(version=version, name="Travel costs", amount=D("250"))
    r = calc.compute(version)["options"][0]
    assert r["treatments_total"] == D("1971.00")          # 2,190 − 10%
    assert r["extras_total"] == D("250.00") and r["total"] == D("2221.00")
    assert sum(v["amount"] for v in r["visits"]) == r["treatments_total"]
    assert sum(p["amount"] for p in r["plan"]) == r["total"] and r["plan"][-1]["extras"]


def test_savings_ignore_extras(version):
    version.show_standard_prices = True
    version.save()
    before = calc.compute(version)["options"][0]["savings"]
    QuotationExtra.objects.create(version=version, name="Hotel", amount=D("300"))
    assert calc.compute(version)["options"][0]["savings"] == before


def test_builder_saves_extras_and_pdf_lists_them(client, django_user_model, version):
    client.force_login(django_user_model.objects.create_user("clinic", password="x" * 12))
    url = reverse("quotations:version", args=[version.pk])
    page = client.get(url)
    data = {k: v for k, v in _form_data(page).items()}
    data.update({"action": "save", "extras-TOTAL_FORMS": "1", "extras-INITIAL_FORMS": "0",
                 "extras-0-name": "Viaggio aereo", "extras-0-amount": "180"})
    response = client.post(url, data)
    assert response.status_code == 302
    assert [(e.name, e.amount) for e in version.extras.all()] == [("Viaggio aereo", D("180.00"))]
    html = pdf.render_html(version)
    assert "Viaggio aereo" in html and "€ 2.370" in html


def test_revise_and_currency_keep_extras(version):
    QuotationExtra.objects.create(version=version, name="Transfer", amount=D("40"))
    ExchangeRate.objects.create(all_per_eur=D("100"))
    services.change_currency(version, "ALL")
    assert version.extras.get().amount == D("4000")
    services.ensure_visit_texts(version)
    services.mark_sent(version)
    new = services.revise(version)
    assert [(e.name, e.amount) for e in new.extras.all()] == [("Transfer", D("4000.00"))]
    assert sorted(new.texts.exclude(visit_no=None).values_list("visit_no", flat=True)) == [1, 2]  # visit sections kept


def _form_data(response):
    """Every field of the builder as the browser would send it (management forms included)."""
    import re

    html = response.content.decode()
    data = {}
    for m in re.finditer(r'<input[^>]*name="([^"]+)"[^>]*>', html):
        tag = m.group(0)
        if 'type="checkbox"' in tag and "checked" not in tag:
            continue
        if "__prefix__" in m.group(1):
            continue
        value = re.search(r'value="([^"]*)"', tag)
        data[m.group(1)] = value.group(1) if value else ""
    for m in re.finditer(r'<select[^>]*name="([^"]+)"[^>]*>(.*?)</select>', html, re.S):
        if "__prefix__" in m.group(1):
            continue
        chosen = re.search(r'<option value="([^"]*)"[^>]*selected', m.group(2))
        data[m.group(1)] = chosen.group(1) if chosen else ""
    for m in re.finditer(r'<textarea[^>]*name="([^"]+)"[^>]*>(.*?)</textarea>', html, re.S):
        if "__prefix__" not in m.group(1):
            data[m.group(1)] = m.group(2)
    data.pop("csrfmiddlewaretoken", None)
    return data
