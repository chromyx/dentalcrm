"""Klinika v2 step 1 (docs/PLAN_KLINIKA_V2.md): work recorded now, priced later. No price is not 0; a visit awaiting
pricing never counts as money; one agreed total for the whole visit; free only when chosen."""

from datetime import date
from decimal import Decimal

import pytest

from apps.audit.models import AuditLog
from apps.clinic.models import Doctor
from apps.finance.models import Payment
from apps.finance.services import price, visit_money, work_split
from apps.people.models import Person
from apps.visits.models import Visit, VisitDoctorShare, VisitItem
from apps.visits.services import save_visit

pytestmark = pytest.mark.django_db
D = Decimal
DAY = date(2026, 3, 10)


@pytest.fixture
def arta():
    return Person.objects.create(first_name="Arta")


def visit(person, pricing=Visit.Pricing.CONFIRMED, **kwargs):
    kwargs.setdefault("currency", "ALL")
    return Visit.objects.create(person=person, status=Visit.Status.DONE, date=DAY, pricing=pricing, **kwargs)


def pay(v, amount):
    return Payment.objects.create(person=v.person, visit=v, amount=D(amount), currency="ALL", date=DAY)


def test_a_treatment_without_a_price_stays_empty_and_is_not_zero(arta):
    v = visit(arta, Visit.Pricing.AWAITING)
    save_visit(v, [{"name": "Mbushje", "teeth": [16], "unit_price": None}], fill_prices=False)
    item = v.items.get()
    assert item.unit_price is None and item.amount == 0 and v.missing_prices == [item]
    assert visit_money(v) == {"status": "awaiting", "total": None, "paid": 0, "remaining": None}
    assert price(arta)["total"] is None or price(arta)["total"] == 0  # never owed


def test_a_visit_awaiting_pricing_is_left_out_of_what_the_patient_owes(arta):
    priced = visit(arta, currency="EUR")
    VisitItem.objects.create(visit=priced, name="Pastrim", unit_price=D("30"))
    waiting = visit(arta, Visit.Pricing.AWAITING, currency="EUR", agreed_total=D("500"))  # typed, not confirmed yet
    VisitItem.objects.create(visit=waiting, name="Kurorë", unit_price=None)
    assert price(arta)["total"] == D("30") and visit_money(waiting)["status"] == "awaiting"


def test_statuses_follow_the_payments(arta):
    v = visit(arta)
    VisitItem.objects.create(visit=v, name="Mbushje", unit_price=D("5000"), quantity=2)
    assert visit_money(v)["status"] == "unpaid"
    pay(v, "4000")
    assert visit_money(v) == {"status": "partial", "total": D("10000"), "paid": D("4000"), "remaining": D("6000")}
    pay(v, "6000")
    assert visit_money(v)["status"] == "paid"


def test_free_is_chosen_and_zero_is_not_free(arta):
    zero = visit(arta)
    VisitItem.objects.create(visit=zero, name="Kontroll", unit_price=D("0"))
    assert visit_money(zero)["status"] == "paid"  # an old 0 visit stays confirmed, never turned into "free" by itself
    free = visit(arta, Visit.Pricing.FREE)
    VisitItem.objects.create(visit=free, name="Kontroll", unit_price=D("2000"))
    assert free.total == 0 and visit_money(free)["status"] == "free"


def test_an_agreed_total_prices_the_treatments_and_other_costs_come_on_top(arta):
    v = visit(arta, agreed_total=D("40000"))
    VisitItem.objects.create(visit=v, name="Kurorë", unit_price=None, teeth=[11, 21])
    VisitItem.objects.create(visit=v, name="Taksi", unit_price=D("2000"), is_extra=True)
    v.discount = D("1000")
    assert (v.subtotal, v.total, v.missing_prices) == (D("42000"), D("41000"), [])


def test_an_agreed_total_goes_to_its_doctor_or_is_shared_as_set(arta):
    eda, gelda = Doctor.objects.get(name="Eda Jemin"), Doctor.objects.get(name="Gelda Lilo")
    v = visit(arta, agreed_total=D("30000"), doctor=eda)
    VisitItem.objects.create(visit=v, name="Heqje", unit_price=None)
    VisitItem.objects.create(visit=v, name="Taksi", unit_price=D("10000"), is_extra=True)
    assert work_split(v) == {eda: D("30000") / D("40000")}  # the taxi part stays with the clinic
    VisitItem.objects.create(visit=v, name="Mbushje", unit_price=None, doctor=gelda)
    VisitDoctorShare.objects.create(visit=v, doctor=eda, amount=D("20000"))
    VisitDoctorShare.objects.create(visit=v, doctor=gelda, amount=D("10000"))
    assert work_split(v) == {eda: D("20000") / D("40000"), gelda: D("10000") / D("40000")}


def test_pricing_changes_are_in_the_history(arta):
    v = visit(arta, Visit.Pricing.AWAITING)
    v.pricing, v.agreed_total = Visit.Pricing.CONFIRMED, D("5000")
    v.save()
    assert AuditLog.objects.filter(object_id=str(v.pk), changes__has_key="agreed_total").exists()
