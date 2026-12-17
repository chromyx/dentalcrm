"""F2b: doctor agreements, opt-in (F2_acceptance.md), with the owner's two rules of 2026-12-16: own work minus its
costs, or a wage; never a percentage. Off by default; agreements from a date; release at full payment or in
proportion; own and other patients' work; extras and costs; wages once per month; currencies apart; nothing paid or
recorded. Synthetic patients only. The worked example and closed months are in test_doctor_pay.py."""

from datetime import date, datetime
from decimal import Decimal

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.clinic.models import Doctor
from apps.core.models import ClinicSettings
from apps.finance import agreements, ledger, services
from apps.finance.forms import DoctorAgreementForm, PayMethodsForm
from apps.finance.models import CreditUse, DoctorAgreement, DoctorPayout, Expense, Payment, SupplierInvoice
from apps.finance.tests.test_ledger import arta, visit  # noqa: F401  (fixture)
from apps.visits.models import VisitItem

pytestmark = pytest.mark.django_db
D = Decimal
MAR, APR = (date(2026, 3, 1), date(2026, 3, 31)), (date(2026, 4, 1), date(2026, 4, 30))
EARLY = date(2026, 1, 1)


def turn_on(*methods):
    s = ClinicSettings.get()
    s.doctor_pay_methods = list(methods or agreements.APPROVED)
    s.save()


def doc(name):
    return Doctor.objects.create(name=name)


def agree(doctor, method="work", valid_from=EARLY, **terms):
    return DoctorAgreement.objects.create(doctor=doctor, method=method, valid_from=valid_from, **terms)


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
    assert pay(a, MAR) == 1000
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
    assert [(h["amount"], h["left"]) for h in result["held"]] == [(D(1000), D(400))]
    ledger.post(arta, D(400), "EUR", visit=v, date=date(2026, 4, 2), request_key="r2")
    ledger.post(arta, D(400), "EUR", visit=v, date=date(2026, 4, 2), request_key="r2")  # the same press again
    assert (pay(a, MAR), pay(a, APR)) == (D(0), D(1000))
    assert agreements.preview(*APR)["held"] == []

    ag.release = DoctorAgreement.Release.PROPORTIONAL
    ag.save()
    assert (pay(a, MAR), pay(a, APR)) == (D(600), D(400))


def test_deposit_counts_only_when_applied_and_follows_the_release_rule(arta):
    turn_on()
    a = doc("Sint A")
    ag = agree(a, release=DoctorAgreement.Release.PROPORTIONAL)
    v = work(arta, a, 1000)
    ledger.post(arta, D(600), "EUR", date=date(2026, 3, 5))  # no work yet
    assert pay(a, MAR) == 0
    ledger.use_credit(arta, v)
    CreditUse.objects.update(created_at=timezone.make_aware(datetime(2026, 4, 3, 9)))  # test-only, not audited
    assert (pay(a, MAR), pay(a, APR)) == (D(0), D(600))
    assert Payment.objects.count() == 1  # applying credit is not a second receipt
    ag.release = DoctorAgreement.Release.FULL
    ag.save()
    assert pay(a, APR) == 0


def test_own_and_other_patients_work_each_doctor_gets_their_own(arta):
    turn_on()
    a, b = doc("Sint A"), doc("Sint B")
    agree(a)
    agree(b)
    work(arta, a, 0, day=date(2026, 2, 1))  # A is the patient's own doctor
    v = work(arta, a, 0)
    v.items.all().delete()
    VisitItem.objects.create(visit=v, name="X", unit_price=D(800), doctor=a)
    VisitItem.objects.create(visit=v, name="Y", unit_price=D(200), doctor=b)
    ledger.post(arta, D(1000), "EUR", visit=v, date=date(2026, 3, 10))
    work(arta, b, 0, day=date(2026, 3, 20))  # later visits never change who owned the patient then
    result = agreements.preview(*MAR)
    assert (row(result, a)["own_pay"], row(result, b)["other_pay"]) == (D(800), D(200))
    assert result["clinic"] == [{"currency": "EUR", "collected": D(1000), "extras": D(0), "doctors": D(1000),
                                 "keeps": D(0)}]


def test_extras_are_never_work(arta):
    turn_on()
    a = doc("Sint A")
    agree(a)
    v = work(arta, a, 800)
    VisitItem.objects.create(visit=v, name="Hotel", unit_price=D(200), is_extra=True)
    ledger.post(arta, D(1000), "EUR", visit=v, date=date(2026, 3, 10))
    result = agreements.preview(*MAR)
    assert row(result, a)["total"] == 800
    assert result["clinic"][0]["extras"] == 200


def test_the_costs_of_the_work_are_taken_off_and_an_invoice_changes_nothing(arta):
    turn_on()
    a = doc("Sint A")
    agree(a)
    v = work(arta, a, 1000)
    lab = Expense.objects.create(person=arta, category=Expense.Category.LAB, amount=D(100), currency="EUR", visit=v,
                                 doctor=a, status=Expense.Status.PLANNED, date=date(2026, 3, 10))
    ledger.post(arta, D(1000), "EUR", visit=v, date=date(2026, 3, 10))
    assert pay(a, MAR) == 900
    lab.invoice = SupplierInvoice.objects.create(supplier="Lab", supplier_key="lab", number="1", date=date(2026, 3, 11),
                                                 currency="EUR", total=D(100))
    lab.save()
    assert pay(a, MAR) == 900
    Expense.objects.create(person=arta, category=Expense.Category.HOTEL, amount=D(50), currency="EUR", visit=v,
                           doctor=a, date=date(2026, 3, 10))  # travel is never a cost of the work
    Expense.objects.create(person=arta, category=Expense.Category.XRAY, amount=D(30), currency="EUR", visit=v,
                           paid_by=Expense.PaidBy.PATIENT, date=date(2026, 3, 10))  # the patient paid it
    assert pay(a, MAR) == 900


def test_proportional_with_lab_rounds_the_cumulative_amount(arta):
    turn_on()
    a = doc("Sint A")
    agree(a, release=DoctorAgreement.Release.PROPORTIONAL)
    v = work(arta, a, 1000)
    Expense.objects.create(person=arta, category=Expense.Category.LAB, amount=D(100), currency="EUR", visit=v,
                           status=Expense.Status.PLANNED, date=date(2026, 3, 10))  # no doctor: the visit's doctor
    ledger.post(arta, D(600), "EUR", visit=v, date=date(2026, 3, 10))
    ledger.post(arta, D(400), "EUR", visit=v, date=date(2026, 4, 2))
    assert (pay(a, MAR), pay(a, APR)) == (D(540), D(360))


def test_a_wage_counts_once_a_month_and_never_the_work_and_percentages_stay_off(arta):
    turn_on()
    s, old = doc("Sint Salary"), doc("Sint Old")
    agree(s, "salary", fixed_amount=D(50000), fixed_currency="ALL")
    agree(old, "fixed_percent", own_pct=D(30), fixed_amount=D(500), fixed_currency="EUR")  # stored before 16.12
    vs = work(arta, s, 1000)
    ledger.post(arta, D(1000), "EUR", visit=vs, date=date(2026, 4, 10))
    assert pay(s, MAR, "ALL") == pay(s, APR, "ALL") == 50000
    assert pay(s, (date(2026, 3, 1), date(2026, 4, 30)), "ALL") == 100000  # two months, two wages
    assert pay(s, APR) == 0 and row(agreements.preview(*APR), s, "ALL")["own_pay"] == 0
    vo = work(arta, old, 1000)
    ledger.post(arta, D(1000), "EUR", visit=vo, date=date(2026, 4, 10), confirm_duplicate=True)
    result = agreements.preview(*APR)
    assert row(result, old) is None  # neither its 30 % nor its fixed amount
    assert any("percentage" in f and "Sint Old" in f for f in result["flags"])


def test_work_on_another_doctors_patient_is_still_their_own_work(arta):
    turn_on()
    a, b = doc("Sint A"), doc("Sint B")
    agree(b)
    work(arta, a, 0, day=date(2026, 2, 1))  # A owns the patient
    other = work(arta, b, 300)
    ledger.post(arta, D(300), "EUR", visit=other, date=date(2026, 3, 10))
    bruno = type(arta).objects.create(first_name="Bruno", last_name="Sintetik")
    own = work(bruno, b, 500)
    ledger.post(bruno, D(500), "EUR", visit=own, date=date(2026, 3, 10))
    result = agreements.preview(*MAR)
    assert (row(result, b)["own_pay"], row(result, b)["other_pay"]) == (D(500), D(300))


def test_the_agreement_of_the_service_date_applies_to_late_receipts(arta):
    turn_on()
    a = doc("Sint A")
    agree(a)
    agree(a, "salary", valid_from=date(2027, 1, 1), fixed_amount=D(50000), fixed_currency="ALL")
    v = work(arta, a, 1000, day=date(2026, 12, 15))
    ledger.post(arta, D(1000), "EUR", visit=v, date=date(2027, 1, 10))
    jan = (date(2027, 1, 1), date(2027, 1, 31))
    assert (pay(a, jan), pay(a, jan, "ALL")) == (D(1000), D(50000))  # December's work, January's wage


def test_refund_after_release_reduces_the_open_period_and_keeps_the_closed_one(arta):
    turn_on()
    a = doc("Sint A")
    agree(a)
    v = work(arta, a, 1000)
    paid = ledger.post(arta, D(1000), "EUR", visit=v, date=date(2026, 3, 10))
    ledger.refund_service(paid, D(100), reason="synthetic", by="owner", date=date(2026, 4, 5))
    assert (pay(a, MAR), pay(a, APR)) == (D(1000), D(-100))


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


def test_currencies_stay_apart(arta):
    turn_on()
    a = doc("Sint A")
    agree(a)
    for price, cur in ((1000, "EUR"), (100000, "ALL")):
        v = work(arta, a, price, cur)
        ledger.post(arta, D(price), cur, visit=v, date=date(2026, 3, 10))
    result = agreements.preview(*MAR)
    assert (row(result, a, "EUR")["total"], row(result, a, "ALL")["total"]) == (D(1000), D(100000))
    assert [c["currency"] for c in result["clinic"]] == ["ALL", "EUR"]


def test_form_offers_only_enabled_approved_methods_and_needs_full_terms():
    a = doc("Sint A")
    assert [c[0] for c in PayMethodsForm().fields["methods"].choices] == ["work", "salary"]
    assert not PayMethodsForm({"methods": ["percent"]}).is_valid()
    form = DoctorAgreementForm(methods=["work"])
    assert [c[0] for c in form.fields["method"].choices] == ["work"]
    assert "own_pct" not in form.fields and "referral_pct" not in form.fields
    bad = DoctorAgreementForm({"doctor": a.pk, "valid_from": "2026-03-01", "method": "salary", "release": "full"},
                              methods=["work"])
    assert "method" in bad.errors
    no_wage = DoctorAgreementForm({"doctor": a.pk, "valid_from": "2026-03-01", "method": "salary", "release": "full"},
                                  methods=["salary"])
    assert "fixed_amount" in no_wage.errors and "fixed_currency" in no_wage.errors
    lek = DoctorAgreementForm({"doctor": a.pk, "valid_from": "2026-03-01", "method": "salary", "release": "full",
                               "fixed_amount": "100.50", "fixed_currency": "ALL"}, methods=["salary"])
    assert "fixed_amount" in lek.errors
    wage_on_work = DoctorAgreementForm({"doctor": a.pk, "valid_from": "2026-03-01", "method": "work",
                                        "release": "full", "fixed_amount": "100", "fixed_currency": "EUR"},
                                       methods=["work"])
    assert "fixed_amount" in wage_on_work.errors
    assert DoctorAgreementForm({"doctor": a.pk, "valid_from": "2026-03-01", "method": "work", "release": "full"},
                               methods=["work"]).is_valid()


def test_page_is_owner_only_and_saves_methods_and_agreements(client, django_user_model):
    url = reverse("finance:agreements")
    client.force_login(django_user_model.objects.create_user("admin", password="x" * 12, is_staff=True))
    assert client.get(url).status_code == 404
    client.force_login(django_user_model.objects.create_superuser("owner", password="x" * 12))
    assert b"Add an agreement" not in client.get(url).content  # off: only the pay methods
    client.post(url, {"action": "methods", "methods": ["percent"]})
    assert ClinicSettings.get().doctor_pay_methods == []  # the percentage stays off
    client.post(url, {"action": "methods", "methods": ["work", "salary"]})
    assert ClinicSettings.get().doctor_pay_methods == ["work", "salary"]
    a = doc("Sint A")
    client.post(url, {"action": "add", "doctor": a.pk, "valid_from": "2026-03-01", "method": "work",
                      "release": "full"})
    ag = DoctorAgreement.objects.get()
    assert b"Add an agreement" in client.get(url).content
    assert client.get(reverse("finance:doctors") + "?period=all").status_code == 200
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
    assert (pay(a, MAR), pay(a, APR)) == (D(1000), D(-1000))


def test_later_refunds_never_release_pay_in_an_earlier_period(arta):
    turn_on()
    a = doc("Sint A")
    agree(a)
    v = work(arta, a, 1000)
    first = ledger.post(arta, D(900), "EUR", visit=v, date=date(2026, 3, 10))
    ledger.post(arta, D(100), "EUR", visit=v, date=date(2026, 4, 2))
    ledger.refund_service(first, D(100), reason="synthetic", by="owner", date=date(2026, 4, 20))
    assert (pay(a, MAR), pay(a, APR)) == (D(0), D(900))
    ledger.refund_service(first, D(100), reason="synthetic", by="owner", date=date(2026, 5, 3))  # a second refund
    assert (pay(a, MAR), pay(a, APR), pay(a, MAY)) == (D(0), D(900), D(-100))


def test_a_refund_before_full_payment_lowers_the_price_from_its_own_date(arta):
    turn_on()
    a = doc("Sint A")
    agree(a)
    v = work(arta, a, 1000)
    first = ledger.post(arta, D(900), "EUR", visit=v, date=date(2026, 3, 10))
    ledger.refund_service(first, D(100), reason="synthetic", by="owner", date=date(2026, 4, 2))
    assert (pay(a, MAR), pay(a, APR)) == (D(0), D(0))  # 800 paid of 900: not fully paid yet
    ledger.post(arta, D(100), "EUR", visit=v, date=date(2026, 5, 4))
    assert (pay(a, MAR), pay(a, APR), pay(a, MAY)) == (D(0), D(0), D(900))


def test_a_reversal_below_the_price_takes_the_release_back_in_its_own_period(arta):
    turn_on()
    a = doc("Sint A")
    agree(a)
    v = work(arta, a, 1000)
    ledger.post(arta, D(900), "EUR", visit=v, date=date(2026, 3, 10))
    last = ledger.post(arta, D(100), "EUR", visit=v, date=date(2026, 4, 2))
    ledger.correct(last, reason="synthetic", by="owner", date=date(2026, 5, 4))  # that money never came
    assert (pay(a, MAR), pay(a, APR), pay(a, MAY)) == (D(0), D(1000), D(-1000))
    assert [(h["amount"], h["left"]) for h in agreements.preview(*MAY)["held"]] == [(D(1000), D(100))]


def test_turning_a_method_off_keeps_past_work_and_wages(arta):
    turn_on()
    a, f = doc("Sint A"), doc("Sint Wage")
    agree(a)
    agree(f, "salary", fixed_amount=D(500), fixed_currency="EUR")
    v = work(arta, a, 1000)
    ledger.post(arta, D(1000), "EUR", visit=v, date=date(2026, 3, 10))
    assert (pay(a, MAR), pay(f, MAR)) == (D(1000), D(500))
    turn_on("salary")  # new agreements may only be wages now
    assert (pay(a, MAR), pay(f, MAR)) == (D(1000), D(500))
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

    assert held(MAR) == [(D(1000), D(100))]
    ledger.refund_service(first, D(200), reason="synthetic", by="owner", date=date(2026, 4, 30))
    assert held(MAR) == [(D(1000), D(100))]
    assert held(APR) == held(MAY) == []
    assert (pay(a, MAR), pay(a, APR), pay(a, MAY)) == (D(0), D(800), D(0))  # the refund takes back its part in April
