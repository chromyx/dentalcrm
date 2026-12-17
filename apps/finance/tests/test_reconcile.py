"""F1 step 1: the read-only reconciliation report finds each cause of a mismatch (docs/kartela/F1.md §2) and changes
nothing. Synthetic patient, fixed dates."""

from datetime import date
from decimal import Decimal
from io import StringIO

import pytest
from django.core.management import call_command

from apps.audit.models import AuditLog
from apps.core.models import ExchangeRate
from apps.finance import reconcile
from apps.finance.models import Payment
from apps.people.models import Person
from apps.visits.models import Visit, VisitItem

pytestmark = pytest.mark.django_db
D = Decimal
DAY = date(2026, 3, 10)


@pytest.fixture
def arta():
    ExchangeRate.objects.create(all_per_eur=D("100"))
    return Person.objects.create(first_name="Arta", last_name="Sintetike")


def visit(person, price, pricing=Visit.Pricing.CONFIRMED):
    v = Visit.objects.create(person=person, status=Visit.Status.DONE, date=DAY, pricing=pricing, currency="ALL")
    VisitItem.objects.create(visit=v, name="Trajtim", unit_price=price)
    return v


def pay(person, amount, currency="ALL", visit=None, **extra):
    return Payment.objects.create(person=person, visit=visit, amount=D(amount), currency=currency, date=DAY, **extra)


def test_every_cause_is_found_and_nothing_changes(arta):
    clean = visit(arta, D("10000"))
    pay(arta, "10000", visit=clean)  # counted on its visit: no cause
    deposit = pay(arta, "200", "EUR")  # G1
    refund = pay(arta, "50", "EUR", kind=Payment.Kind.REFUND)  # G1, negative
    mixed = visit(arta, D("60000"))
    in_euro = pay(arta, "500", "EUR", visit=mixed)  # G2
    early = pay(arta, "2000", visit=visit(arta, None, Visit.Pricing.AWAITING))  # S12
    gift = pay(arta, "500", visit=visit(arta, D("2000"), Visit.Pricing.FREE))  # S13
    pay(arta, "3000", status=Payment.Status.EXPECTED)  # not paid yet: never counted
    before = (Payment.all_objects.count(), AuditLog.objects.count())

    data = reconcile.report()

    assert data["checked"] == 1 and len(data["patients"]) == 1
    row = data["patients"][0]
    assert {i["payment"]: i["cause"] for i in row["outside"]} == {
        deposit.pk: reconcile.DEPOSIT, refund.pk: reconcile.DEPOSIT, in_euro.pk: reconcile.CURRENCY,
        early.pk: reconcile.BEFORE_PRICE, gift.pk: reconcile.ON_FREE}
    assert data["causes"][reconcile.DEPOSIT] == {"EUR": D("150")}
    # the visits, per currency: 10 000 + 60 000 (+ the free one at 0); the 500 EUR does not reach the ALL visit
    assert row["visits"]["ALL"] == {"total": D("70000"), "paid": D("10500"), "remaining": D("60000")}
    assert data["totals"] == {("ALL", "2026-03", "-"): D("12500"), ("EUR", "2026-03", "-"): D("650")}
    assert (Payment.all_objects.count(), AuditLog.objects.count()) == before  # read only


def test_the_command_shows_numbers_not_names(arta):
    pay(arta, "200", "EUR")
    out = StringIO()
    call_command("finance_reconcile", stdout=out)
    text = out.getvalue()
    assert f"patient #{arta.pk}" in text and "G1 deposit without a visit: 200.00 EUR" in text
    assert "Arta" not in text and "Sintetike" not in text and text.rstrip().endswith("Nothing was changed.")
