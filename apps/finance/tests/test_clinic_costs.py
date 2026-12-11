"""Clinic costs (water, electricity, implants...) and the Finances tabs Klinika | Meta | All (owner, 2026-12-11)."""

from datetime import date
from decimal import Decimal

import pytest
from django.urls import reverse

from apps.accounts.models import User
from apps.core.models import ClinicSettings
from apps.finance.models import ClinicCost, Payment
from apps.finance.services import clinic_overview, export_csv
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
    ClinicCost.objects.create(kind="Water", amount=D("10"), currency="EUR", part="klinika", date=date(2026, 1, 3))
    ClinicCost.objects.create(kind="Electricity", amount=D("20"), currency="EUR", part="shared", date=date(2026, 1, 3))
    ClinicCost.objects.create(kind="Implants", amount=D("5"), currency="EUR", part="meta", date=date(2026, 1, 4))


def test_shared_cost_split_by_the_setting():
    cost = ClinicCost(amount=D("100"), amount_eur=D("100"), part="shared")
    assert (cost.share_eur("all", 60), cost.share_eur("klinika", 60), cost.share_eur("meta", 60)) == (D("100"), D("60.00"), D("40.00"))
    own = ClinicCost(amount_eur=D("30"), part="klinika")
    assert (own.share_eur("klinika", 60), own.share_eur("meta", 60)) == (D("30"), D("0"))


def test_tabs_count_their_own_patients_and_costs(money_in_january):
    klinika, meta, everything = (clinic_overview(*JAN, part=part) for part in ("klinika", "meta", "all"))
    assert (klinika["received"], klinika["costs"]) == (D("100.00"), D("20.00"))  # water 10 + half the electricity
    assert (meta["received"], meta["costs"]) == (D("200.00"), D("15.00"))  # implants 5 + half the electricity
    assert (everything["received"], everything["costs"]) == (D("300.00"), D("35.00"))
    assert {g["key"]: g["costs"] for g in everything["balance"]} == {"meta": D("15.00"), "klinika": D("20.00")}
    assert {label for label, _a, _p in klinika["cost_groups"]} == {"Water", "Electricity"}
    assert [r["person"].first_name for r in klinika["rows"]] == ["Gledis"]
    assert klinika["chart"][-1]["costs"] == D("20.00")
    assert "Water" in export_csv(None, None)


def test_costs_pages(client, money_in_january):
    client.force_login(User.objects.create_user("admin", password="x", is_staff=True))
    assert client.post(reverse("finance:cost_create"), {"date": "2026-01-09", "kind": "Ujë", "amount": "40", "currency": "EUR",
                                                        "part": "shared"}).status_code == 302
    page = client.get(reverse("finance:costs") + "?period=all").content.decode()
    assert "Ujë" in page and "Electricity" in page
    client.post(reverse("finance:costs"), {"klinika_share": "70"})
    assert ClinicSettings.get().klinika_share == 70
    client.post(reverse("finance:costs"), {"klinika_share": "150"})
    assert ClinicSettings.get().klinika_share == 70
    cost = ClinicCost.objects.get(kind="Ujë")
    client.post(reverse("finance:cost_edit", args=[cost.pk]), {"archive": "1"})
    assert not ClinicCost.objects.filter(kind="Ujë").exists() and ClinicCost.all_objects.filter(kind="Ujë").exists()
    page = client.get(reverse("finance:overview") + "?period=all&part=klinika").content.decode()
    assert "Received by doctor" in page and "Balance: Meta and Klinika" not in page


def test_staff_never_see_clinic_costs(client):
    client.force_login(User.objects.create_user("reception", password="x"))
    assert client.get(reverse("finance:costs")).status_code == 403
    assert client.get(reverse("finance:cost_create")).status_code == 403
