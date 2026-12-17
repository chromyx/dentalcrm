"""F2b: doctor agreements, opt-in, a preview only (F2_acceptance.md). Off by default; agreements from a date; pay
methods; release at full payment or in proportion; own and other patients' work; extras and lab costs; fixed amounts
once per month; explicit referrals; currencies apart; nothing paid or recorded. Synthetic patients only."""

from datetime import date, datetime
from decimal import Decimal

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.clinic.models import Doctor
from apps.core.models import ClinicSettings
from apps.finance import agreements, ledger, services
from apps.finance.forms import DoctorAgreementForm
from apps.finance.models import CreditUse, DoctorAgreement, DoctorPayout, Expense, Payment, SupplierInvoice
from apps.finance.tests.test_ledger import arta, visit  # noqa: F401  (fixture)
from apps.visits.models import VisitItem

pytestmark = pytest.mark.django_db
D = Decimal
MAR, APR = (date(2026, 3, 1), date(2026, 3, 31)), (date(2026, 4, 1), date(2026, 4, 30))
EARLY = date(2026, 1, 1)


def turn_on(*methods):
    s = ClinicSettings.get()
    s.doctor_pay_methods = list(methods or DoctorAgreement.Method.values)
    s.save()


def doc(name):
    return Doctor.objects.create(name=name)


def agree(doctor, method="percent", valid_from=EARLY, **terms):
    return DoctorAgreement.objects.create(doctor=doctor, method=method, valid_from=valid_from,
                                          **({"own_pct": D(30)} | terms))


def work(person, doctor, price, currency="EUR", day=date(2026, 3, 10)):
    v = visit(person, D(price), currency)
    v.doctor, v.date = doctor, day
    v.save()
    return v


def row(result, doctor, cur="EUR"):
    return next((r for r in result["rows"] if r["doctor"] == doctor and r["currency"] == cur), None)


def pay(doctor, period, cur="EUR"):
    r = row(agreements.preview(*period), doctor, cur)
    return r["total"] if r else D(0)


def test_off_by_default_and_nothing_changes_until_enabled(arta):
    a = doc("Sint A")
    agree(a)
    v = work(arta, a, 1000)
    ledger.post(arta, D(1000), "EUR", visit=v, date=date(2026, 3, 10))
    before = services.doctors_money()
    assert agreements.preview(*MAR) == {"enabled": [], "rows": [], "clinic": [], "held": [], "flags": []}
    turn_on()
    assert pay(a, MAR) == 300
    assert services.doctors_money() == before  # Finances → Doctors keeps its own numbers
    assert DoctorPayout.objects.count() == 0  # a preview pays nothing


def test_full_release_by_default_then_proportional_by_agreement_and_retries_add_nothing(arta):
    turn_on()
    a = doc("Sint A")
    ag = agree(a)
    v = work(arta, a, 1000)
    ledger.post(arta, D(600), "EUR", visit=v, date=date(2026, 3, 10), request_key="r1")
    result = agreements.preview(*MAR)
    assert row(result, a)["own_pay"] == 0 and row(result, a)["own_work"] == 600
    assert [(h["amount"], h["left"]) for h in result["held"]] == [(D(300), D(400))]
    ledger.post(arta, D(400), "EUR", visit=v, date=date(2026, 4, 2), request_key="r2")
    ledger.post(arta, D(400), "EUR", visit=v, date=date(2026, 4, 2), request_key="r2")  # the same press again
    assert (pay(a, MAR), pay(a, APR)) == (D(0), D(300))
    assert agreements.preview(*APR)["held"] == []

    ag.release = DoctorAgreement.Release.PROPORTIONAL
    ag.save()
    assert (pay(a, MAR), pay(a, APR)) == (D(180), D(120))


def test_deposit_counts_only_when_applied_and_follows_the_release_rule(arta):
    turn_on()
    a = doc("Sint A")
    ag = agree(a, release=DoctorAgreement.Release.PROPORTIONAL)
    v = work(arta, a, 1000)
    ledger.post(arta, D(600), "EUR", date=date(2026, 3, 5))  # no work yet
    assert pay(a, MAR) == 0
    ledger.use_credit(arta, v)
    CreditUse.objects.update(created_at=timezone.make_aware(datetime(2026, 4, 3, 9)))  # test-only, not audited
    assert (pay(a, MAR), pay(a, APR)) == (D(0), D(180))
    assert Payment.objects.count() == 1  # applying credit is not a second receipt
    ag.release = DoctorAgreement.Release.FULL
    ag.save()
    assert pay(a, APR) == 0


def test_own_and_other_patients_work_no_referral_by_default(arta):
    turn_on()
    a, b = doc("Sint A"), doc("Sint B")
    agree(a, other_pct=D(30))
    agree(b, other_pct=D(30))
    work(arta, a, 0, day=date(2026, 2, 1))  # A is the patient's own doctor
    v = work(arta, a, 0)
    v.items.all().delete()
    VisitItem.objects.create(visit=v, name="X", unit_price=D(800), doctor=a)
    VisitItem.objects.create(visit=v, name="Y", unit_price=D(200), doctor=b)
    ledger.post(arta, D(1000), "EUR", visit=v, date=date(2026, 3, 10))
    work(arta, b, 0, day=date(2026, 3, 20))  # later visits never change who owned the patient then
    result = agreements.preview(*MAR)
    assert (row(result, a)["own_pay"], row(result, b)["other_pay"]) == (D(240), D(60))
    assert row(result, a)["referral_in"] == row(result, b)["referral_out"] == 0
    assert result["clinic"] == [{"currency": "EUR", "collected": D(1000), "extras": D(0), "doctors": D(300),
                                 "keeps": D(700)}]


def test_extras_are_never_work(arta):
    turn_on()
    a = doc("Sint A")
    agree(a)
    v = work(arta, a, 800)
    VisitItem.objects.create(visit=v, name="Hotel", unit_price=D(200), is_extra=True)
    ledger.post(arta, D(1000), "EUR", visit=v, date=date(2026, 3, 10))
    result = agreements.preview(*MAR)
    assert row(result, a)["total"] == 240
    assert result["clinic"][0]["extras"] == 200


def test_lab_cost_only_when_agreed_prorated_and_an_invoice_changes_nothing(arta):
    turn_on()
    a = doc("Sint A")
    ag = agree(a)
    v = work(arta, a, 1000)
    lab = Expense.objects.create(person=arta, category=Expense.Category.LAB, amount=D(100), currency="EUR", visit=v,
                                 doctor=a, status=Expense.Status.PLANNED, date=date(2026, 3, 10))
    ledger.post(arta, D(1000), "EUR", visit=v, date=date(2026, 3, 10))
    assert pay(a, MAR) == 300
    ag.lab_deduct = True
    ag.save()
    assert pay(a, MAR) == 270
    lab.invoice = SupplierInvoice.objects.create(supplier="Lab", supplier_key="lab", number="1", date=date(2026, 3, 11),
                                                 currency="EUR", total=D(100))
    lab.save()
    assert pay(a, MAR) == 270


def test_proportional_with_lab_rounds_the_cumulative_amount(arta):
    turn_on()
    a = doc("Sint A")
    agree(a, release=DoctorAgreement.Release.PROPORTIONAL, lab_deduct=True)
    v = work(arta, a, 1000)
    Expense.objects.create(person=arta, category=Expense.Category.LAB, amount=D(100), currency="EUR", visit=v,
                           status=Expense.Status.PLANNED, date=date(2026, 3, 10))  # no doctor: the visit's doctor
    ledger.post(arta, D(600), "EUR", visit=v, date=date(2026, 3, 10))
    ledger.post(arta, D(400), "EUR", visit=v, date=date(2026, 4, 2))
    assert (pay(a, MAR), pay(a, APR)) == (D(162), D(108))


def test_fixed_plus_percent_never_doubles_and_salary_is_fixed(arta):
    turn_on()
    a, s = doc("Sint A"), doc("Sint Salary")
    agree(a, "fixed_percent", fixed_amount=D(500), fixed_currency="EUR")
    agree(s, "salary", own_pct=None, fixed_amount=D(50000), fixed_currency="ALL")
    v = work(arta, a, 1000)
    ledger.post(arta, D(1000), "EUR", visit=v, date=date(2026, 3, 10))
    assert pay(a, MAR) == pay(a, MAR) == 800  # rerunning adds nothing
    assert pay(a, (date(2026, 3, 1), date(2026, 4, 30))) == 1300  # two months, two fixed amounts
    vs = work(arta, s, 1000)
    ledger.post(arta, D(1000), "EUR", visit=vs, date=date(2026, 4, 10), confirm_duplicate=True)
    assert pay(s, MAR, "ALL") == pay(s, APR, "ALL") == 50000
    assert row(agreements.preview(*APR), s)["own_pay"] == 0


def test_all_own_work_and_undefined_other_work_is_flagged(arta):
    turn_on()
    a, b = doc("Sint A"), doc("Sint B")
    agree(b, "own_all", own_pct=None)
    work(arta, a, 0, day=date(2026, 2, 1))  # A owns the patient
    other = work(arta, b, 300)
    ledger.post(arta, D(300), "EUR", visit=other, date=date(2026, 3, 10))
    bruno = type(arta).objects.create(first_name="Bruno", last_name="Sintetik")
    own = work(bruno, b, 500)
    ledger.post(bruno, D(500), "EUR", visit=own, date=date(2026, 3, 10))
    result = agreements.preview(*MAR)
    assert (row(result, b)["own_pay"], row(result, b)["other_pay"]) == (D(500), D(0))
    assert any("not agreed" in f for f in result["flags"])


def test_the_agreement_of_the_service_date_applies_to_late_receipts(arta):
    turn_on()
    a = doc("Sint A")
    agree(a)
    agree(a, valid_from=date(2027, 1, 1), own_pct=D(40))
    v = work(arta, a, 1000, day=date(2026, 12, 15))
    ledger.post(arta, D(1000), "EUR", visit=v, date=date(2027, 1, 10))
    assert pay(a, (date(2027, 1, 1), date(2027, 1, 31))) == 300


def test_refund_after_release_reduces_the_open_period_and_keeps_the_closed_one(arta):
    turn_on()
    a = doc("Sint A")
    agree(a)
    v = work(arta, a, 1000)
    paid = ledger.post(arta, D(1000), "EUR", visit=v, date=date(2026, 3, 10))
    ledger.refund_service(paid, D(100), reason="synthetic", by="owner", date=date(2026, 4, 5))
    assert (pay(a, MAR), pay(a, APR)) == (D(300), D(-30))


def test_missing_shares_are_flagged_never_guessed(arta):
    turn_on()
    a, b = doc("Sint A"), doc("Sint B")
    agree(a)
    agree(b)
    v = work(arta, a, 0)
    v.items.all().delete()
    VisitItem.objects.create(visit=v, name="X", unit_price=D(500), doctor=a)
    VisitItem.objects.create(visit=v, name="Y", unit_price=D(500), doctor=b)
    v.agreed_total = D(900)
    v.save()
    ledger.post(arta, D(900), "EUR", visit=v, date=date(2026, 3, 10))
    result = agreements.preview(*MAR)
    assert result["rows"] == [] and any("no share" in f for f in result["flags"])


def test_explicit_referral_preview_both_doctors_and_the_clinic(arta):
    turn_on()
    a, b = doc("Sint A"), doc("Sint B")
    agree(a)
    agree(b, other_pct=D(30), referral_pct=D(10), referral_payer="doctor", referral_basis="work")
    work(arta, a, 0, day=date(2026, 2, 1))
    v = work(arta, b, 200)
    ledger.post(arta, D(200), "EUR", visit=v, date=date(2026, 3, 10))
    result = agreements.preview(*MAR)
    assert (row(result, b)["other_pay"], row(result, b)["referral_out"], row(result, b)["total"]) == (D(60), D(20), D(40))
    assert row(result, a)["referral_in"] == row(result, a)["total"] == 20
    assert result["clinic"][0]["keeps"] == 140
    DoctorAgreement.objects.filter(doctor=b).update(referral_payer="clinic")  # test-only, not audited
    result = agreements.preview(*MAR)
    assert row(result, b)["total"] == 60 and result["clinic"][0]["keeps"] == 120


def test_currencies_stay_apart(arta):
    turn_on()
    a = doc("Sint A")
    agree(a)
    for price, cur in ((1000, "EUR"), (100000, "ALL")):
        v = work(arta, a, price, cur)
        ledger.post(arta, D(price), cur, visit=v, date=date(2026, 3, 10))
    result = agreements.preview(*MAR)
    assert (row(result, a, "EUR")["total"], row(result, a, "ALL")["total"]) == (D(300), D(30000))
    assert [c["currency"] for c in result["clinic"]] == ["ALL", "EUR"]


def test_form_offers_only_enabled_methods_and_needs_full_terms():
    a = doc("Sint A")
    form = DoctorAgreementForm(methods=["percent"])
    assert [c[0] for c in form.fields["method"].choices] == ["percent"]
    bad = DoctorAgreementForm({"doctor": a.pk, "valid_from": "2026-03-01", "method": "salary", "release": "full"},
                              methods=["percent"])
    assert "method" in bad.errors
    partial = DoctorAgreementForm({"doctor": a.pk, "valid_from": "2026-03-01", "method": "percent", "release": "full",
                                   "own_pct": "30", "referral_pct": "10"}, methods=["percent"])
    assert "referral_pct" in partial.errors
    no_rate = DoctorAgreementForm({"doctor": a.pk, "valid_from": "2026-03-01", "method": "percent", "release": "full"},
                                  methods=["percent"])
    assert "own_pct" in no_rate.errors
    lek = DoctorAgreementForm({"doctor": a.pk, "valid_from": "2026-03-01", "method": "salary", "release": "full",
                               "fixed_amount": "100.50", "fixed_currency": "ALL"}, methods=["salary"])
    assert "fixed_amount" in lek.errors


def test_page_is_owner_only_and_saves_methods_and_agreements(client, django_user_model):
    url = reverse("finance:agreements")
    client.force_login(django_user_model.objects.create_user("admin", password="x" * 12, is_staff=True))
    assert client.get(url).status_code == 404
    client.force_login(django_user_model.objects.create_superuser("owner", password="x" * 12))
    assert b"Add an agreement" not in client.get(url).content  # off: only the pay methods
    client.post(url, {"action": "methods", "methods": ["percent"]})
    assert ClinicSettings.get().doctor_pay_methods == ["percent"]
    a = doc("Sint A")
    client.post(url, {"action": "add", "doctor": a.pk, "valid_from": "2026-03-01", "method": "percent",
                      "own_pct": "30", "release": "full"})
    ag = DoctorAgreement.objects.get()
    assert client.get(url + "?period=all").status_code == 200
    client.post(url, {"action": "archive", "pk": ag.pk})
    assert not DoctorAgreement.objects.exists() and DoctorAgreement.all_objects.count() == 1


MAY = (date(2026, 5, 1), date(2026, 5, 31))


def test_full_refund_keeps_the_released_period(arta):
    turn_on()
    a = doc("Sint A")
    agree(a)
    v = work(arta, a, 1000)
    paid = ledger.post(arta, D(1000), "EUR", visit=v, date=date(2026, 3, 10))
    ledger.refund_service(paid, D(1000), reason="synthetic", by="owner", date=date(2026, 4, 5))
    assert (pay(a, MAR), pay(a, APR)) == (D(300), D(-300))


def test_later_refunds_never_release_pay_in_an_earlier_period(arta):
    turn_on()
    a = doc("Sint A")
    agree(a)
    v = work(arta, a, 1000)
    first = ledger.post(arta, D(900), "EUR", visit=v, date=date(2026, 3, 10))
    ledger.post(arta, D(100), "EUR", visit=v, date=date(2026, 4, 2))
    ledger.refund_service(first, D(100), reason="synthetic", by="owner", date=date(2026, 4, 20))
    assert (pay(a, MAR), pay(a, APR)) == (D(0), D(270))
    ledger.refund_service(first, D(100), reason="synthetic", by="owner", date=date(2026, 5, 3))  # a second refund
    assert (pay(a, MAR), pay(a, APR), pay(a, MAY)) == (D(0), D(270), D(-30))


def test_a_refund_before_full_payment_lowers_the_price_from_its_own_date(arta):
    turn_on()
    a = doc("Sint A")
    agree(a)
    v = work(arta, a, 1000)
    first = ledger.post(arta, D(900), "EUR", visit=v, date=date(2026, 3, 10))
    ledger.refund_service(first, D(100), reason="synthetic", by="owner", date=date(2026, 4, 2))
    assert (pay(a, MAR), pay(a, APR)) == (D(0), D(0))  # 800 paid of 900: not fully paid yet
    ledger.post(arta, D(100), "EUR", visit=v, date=date(2026, 5, 4))
    assert (pay(a, MAR), pay(a, APR), pay(a, MAY)) == (D(0), D(0), D(270))


def test_a_reversal_below_the_price_takes_the_release_back_in_its_own_period(arta):
    turn_on()
    a = doc("Sint A")
    agree(a)
    v = work(arta, a, 1000)
    ledger.post(arta, D(900), "EUR", visit=v, date=date(2026, 3, 10))
    last = ledger.post(arta, D(100), "EUR", visit=v, date=date(2026, 4, 2))
    ledger.correct(last, reason="synthetic", by="owner", date=date(2026, 5, 4))  # that money never came
    assert (pay(a, MAR), pay(a, APR), pay(a, MAY)) == (D(0), D(300), D(-300))
    assert [(h["amount"], h["left"]) for h in agreements.preview(*MAY)["held"]] == [(D(300), D(100))]


def test_turning_a_method_off_keeps_past_work_and_fixed_amounts(arta):
    turn_on()
    a, f = doc("Sint A"), doc("Sint Fixed")
    agree(a)
    agree(f, "fixed_percent", fixed_amount=D(500), fixed_currency="EUR")
    v = work(arta, a, 1000)
    ledger.post(arta, D(1000), "EUR", visit=v, date=date(2026, 3, 10))
    assert (pay(a, MAR), pay(f, MAR)) == (D(300), D(500))
    turn_on("salary")  # new agreements may only be salaries now
    assert (pay(a, MAR), pay(f, MAR)) == (D(300), D(500))
    assert not any("no agreement" in t for t in agreements.preview(*MAR)["flags"])


def test_held_pay_shows_what_was_left_at_the_period_end(arta):
    """F2b_recheck.md: a later refund lowers today's price, never what was still due when the period closed."""
    turn_on()
    a = doc("Sint A")
    agree(a)
    v = work(arta, a, 1000)
    first = ledger.post(arta, D(900), "EUR", visit=v, date=date(2026, 3, 10))
    ledger.post(arta, D(100), "EUR", visit=v, date=date(2026, 4, 1))

    def held(period):
        return [(h["amount"], h["left"]) for h in agreements.preview(*period)["held"]]

    assert held(MAR) == [(D(300), D(100))]
    ledger.refund_service(first, D(200), reason="synthetic", by="owner", date=date(2026, 4, 30))
    assert held(MAR) == [(D(300), D(100))]
    assert held(APR) == held(MAY) == []
    assert (pay(a, MAR), pay(a, APR), pay(a, MAY)) == (D(0), D(240), D(0))  # the refund takes back its part in April
