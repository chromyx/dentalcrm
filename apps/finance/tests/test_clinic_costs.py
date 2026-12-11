"""Clinic costs (water, electricity, implants...) on Finances, the clinic's everyday money (owner, 2026-12-11)."""

from datetime import date
from decimal import Decimal

import pytest
from django.urls import reverse

from apps.accounts.models import User
from apps.finance.models import ClinicCost, Payment
from apps.finance.services import clinic_overview, export_csv
from apps.marketing.models import AdSpend
from apps.people.models import Person
from apps.people.services import make_patient

pytestmark = pytest.mark.django_db
D = Decimal
JAN = ("custom", date(2026, 1, 1), date(2026, 1, 31))


@pytest.fixture
def money_in_january():
    local = Person.objects.create(first_name="Gledis")
    italian = Person.objects.create(first_name="Marco", international=True)
    for person, amount in ((local, "100"), (italian, "200")):
        make_patient(person)
        Payment.objects.create(person=person, amount=D(amount), method="cash", date=date(2026, 1, 5))
    ClinicCost.objects.create(kind="Water", amount=D("10"), currency="EUR", date=date(2026, 1, 3))
    ClinicCost.objects.create(kind="Electricity", amount=D("20"), currency="EUR", date=date(2026, 1, 3))
    AdSpend.objects.create(campaign_name="Ads", date=date(2026, 1, 3), spend=D("40"), spend_eur=D("40"))


def test_every_patient_and_every_clinic_cost_counts_and_ads_stay_on_campaigns(money_in_january):
    data = clinic_overview(*JAN)
    assert (data["received"], data["costs"]) == (D("300.00"), D("30.00"))  # no advertising: that is on Campaigns
    assert {label for label, _a, _p in data["cost_groups"]} == {"Water", "Electricity"}
    assert {r["person"].first_name for r in data["rows"]} == {"Gledis", "Marco"}
    assert data["chart"][-1]["costs"] == D("30.00")
    assert "Water" in export_csv(None, None)


def test_costs_pages(client, money_in_january):
    client.force_login(User.objects.create_user("admin", password="x", is_staff=True))
    assert client.post(reverse("finance:cost_create"), {"date": "2026-01-09", "kind": "Ujë", "amount": "40",
                                                        "currency": "EUR"}).status_code == 302
    page = client.get(reverse("finance:costs") + "?period=all").content.decode()
    assert "Ujë" in page and "Electricity" in page
    cost = ClinicCost.objects.get(kind="Ujë")
    client.post(reverse("finance:cost_edit", args=[cost.pk]), {"archive": "1"})
    assert not ClinicCost.objects.filter(kind="Ujë").exists() and ClinicCost.all_objects.filter(kind="Ujë").exists()
    page = client.get(reverse("finance:overview") + "?period=all").content.decode()
    assert "Received by doctor" in page and "Balance: Meta and Klinika" not in page and "Campaigns</h2>" not in page


def test_staff_never_see_clinic_costs(client):
    client.force_login(User.objects.create_user("reception", password="x"))
    assert client.get(reverse("finance:costs")).status_code == 403
    assert client.get(reverse("finance:cost_create")).status_code == 403
