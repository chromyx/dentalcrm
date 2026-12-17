"""F2a: a doctor's money counts only what was applied to the visit of their work (never the part left as credit),
credit when it is used (on that day, no second receipt), the confirmed conversion, refunds and reversals once, extras
and missing assignments with the clinic, agreed splits as set. Synthetic patients only."""

from datetime import date, datetime
from decimal import Decimal

import pytest
from django.utils import timezone

from apps.clinic.models import Doctor
from apps.finance import ledger, services
from apps.finance.models import CreditUse, Payment
from apps.finance.tests.test_ledger import DAY, arta, visit  # noqa: F401  (fixture)
from apps.visits.models import VisitDoctorShare, VisitItem

pytestmark = pytest.mark.django_db
D = Decimal


def doc(name):
    return Doctor.objects.create(name=name)


def work(person, doctor, price, currency="EUR"):
    v = visit(person, D(price), currency)
    v.doctor = doctor
    v.save()
    return v


def got(doctor, start=None, end=None, cur="EUR"):
    row = next(r for r in services.doctors_money(start, end)["rows"] if r["doctor"].pk == doctor.pk)
    return row["received"].get(cur, D("0"))


def test_overpayment_credit_used_later_goes_to_the_other_doctor_and_cash_is_unchanged(arta):
    a, b = doc("Sint A"), doc("Sint B")
    va, vb = work(arta, a, 600), work(arta, b, 100)
    ledger.post(arta, D(700), "EUR", visit=va, date=DAY)
    assert (got(a), got(b)) == (D(600), D(0))
    ledger.use_credit(arta, vb)
    assert (got(a), got(b)) == (D(600), D(100))
    assert ledger.received(Payment.objects.all()) == {"EUR": D(700)}  # applying credit is not a second receipt


def test_credit_counts_on_the_day_it_is_used(arta):
    a = doc("Sint A")
    v = work(arta, a, 100)
    ledger.post(arta, D(100), "EUR", date=date(2026, 11, 30))  # a deposit, no work yet
    ledger.use_credit(arta, v)
    CreditUse.objects.update(created_at=timezone.make_aware(datetime(2026, 12, 1, 9)))  # test-only, not audited
    assert got(a, date(2026, 11, 1), date(2026, 11, 30)) == 0
    assert got(a, date(2026, 12, 1), date(2026, 12, 31)) == 100
    assert got(a) == 100


def test_other_currency_counts_at_the_confirmed_rate_in_the_visits_currency(arta):
    a = doc("Sint A")
    v = work(arta, a, 100)
    p = ledger.post(arta, D(12000), "ALL", visit=v, applied_rate=D("0.01"), date=DAY)
    assert (p.amount, p.currency, p.applied_amount) == (D(12000), "ALL", D(100))  # original kept, 20 € left as credit
    assert got(a) == 100 and got(a, cur="ALL") == 0


def test_service_refund_and_support_reversal_count_once(arta):
    a = doc("Sint A")
    v = work(arta, a, 300)
    paid = ledger.post(arta, D(300), "EUR", visit=v, date=DAY)
    ledger.refund_service(paid, D(50), reason="synthetic", by="owner", date=DAY)
    assert got(a) == 250
    other = work(arta, a, 200)
    wrong = ledger.post(arta, D(200), "EUR", visit=other, date=DAY)
    ledger.correct(wrong, reason="synthetic", by="owner", amount=D(150), date=DAY)
    assert got(a) == 400  # 250 + (200 - 200 + 150)


def test_extras_unassigned_work_and_agreed_split(arta):
    a, b = doc("Sint A"), doc("Sint B")
    v = work(arta, a, 800)
    VisitItem.objects.create(visit=v, name="Hotel", unit_price=D(200), is_extra=True)
    ledger.post(arta, D(1000), "EUR", visit=v, date=DAY)
    assert got(a) == 800  # the hotel stays with the clinic

    nobody = visit(arta, D(100))  # no doctor on the visit or the row
    ledger.post(arta, D(100), "EUR", visit=nobody, date=DAY)
    assert got(a) == 800 and got(b) == 0

    shared = work(arta, a, 0)
    shared.items.all().delete()
    VisitItem.objects.create(visit=shared, name="X", unit_price=D(500), doctor=a)
    VisitItem.objects.create(visit=shared, name="Y", unit_price=D(500), doctor=b)
    shared.agreed_total = D(900)
    shared.save()
    VisitDoctorShare.objects.create(visit=shared, doctor=a, amount=D(600))
    VisitDoctorShare.objects.create(visit=shared, doctor=b, amount=D(300))
    ledger.post(arta, D(1000), "EUR", visit=shared, date=DAY, confirm_duplicate=True)  # 100 above the agreed total stays credit
    assert (got(a), got(b)) == (D(1400), D(300))


def test_referral_uses_the_applied_amount(arta):
    a, b = doc("Sint A"), doc("Sint B")
    work(arta, a, 0)  # the first visit makes A the patient's own doctor
    arta.referral_pct = D(10)
    arta.save()
    vb = work(arta, b, 600)
    ledger.post(arta, D(700), "EUR", visit=vb, date=DAY)
    owing = services.doctors_money()["owing"]
    assert [(o["from"], o["to"], o["amount"]) for o in owing] == [(b, a, D("60.00"))]
    statement = services.doctor_statement(b)
    assert statement["balance"]["row"]["received"] == {"EUR": D("600.00")}
