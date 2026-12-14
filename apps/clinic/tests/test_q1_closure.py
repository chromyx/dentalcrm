"""Q1 closure (DOREZIMI "Q1 · Rishikimi" §5): the same payment key sent with another method or visit, two
past appointments and a date change on the Klinika visit, and saved doctor reports across months. Synthetic only."""
from datetime import date, timedelta
from decimal import Decimal as D

import pytest
from django.core.exceptions import ValidationError

from apps.clinic import services as clinic
from apps.finance import ledger
from apps.finance import obligations as f3
from apps.finance.models import DoctorPaymentReport, Payment
from apps.finance.services import doctors_money
from apps.finance.tests.test_f3a import patient
from apps.visits.models import Appointment, Visit, VisitItem

from .test_k0_findings import _two_debts, gelda, waiting_visit  # noqa: F401  (fixture)
from .test_registration_retry import book, case, form  # noqa: F401  (fixture)

pytestmark = pytest.mark.django_db


# ---------- the same page key with another method or visit is refused, never answered as saved ----------

def test_the_same_key_with_another_method_is_refused(gelda):
    a, b = _two_debts(gelda)
    ledger.post(a.person, D("500"), "ALL", method=Payment.Method.CASH, request_key="q1c-one")
    with pytest.raises(ValidationError):  # Back, card chosen instead of cash, Check → Save with the old key
        ledger.post(a.person, D("500"), "ALL", method=Payment.Method.CARD, request_key="q1c-one")
    clinic.pay_visits(a.person, {a: D("1000")}, method=Payment.Method.CASH, request_key="q1c-split")
    with pytest.raises(ValidationError):
        clinic.pay_visits(a.person, {a: D("1000")}, method=Payment.Method.TRANSFER, request_key="q1c-split")
    clinic.price_and_pay(b, paid=D("1000"), method=Payment.Method.CASH, request_key="q1c-price", confirm_duplicate=True)
    with pytest.raises(ValidationError):
        clinic.price_and_pay(b, paid=D("1000"), method=Payment.Method.CARD, request_key="q1c-price")
    assert set(Payment.objects.values_list("method", flat=True)) == {Payment.Method.CASH}
    assert Payment.objects.count() == 3


def test_the_same_key_for_another_visit_is_refused(gelda):
    a, b = _two_debts(gelda)
    first = ledger.post(a.person, D("500"), "ALL", visit=a, request_key="q1c-visit")
    assert ledger.post(a.person, D("500"), "ALL", visit=a, request_key="q1c-visit") == first  # a real retry
    with pytest.raises(ValidationError):  # the same page, now pointed at the other visit
        ledger.post(a.person, D("500"), "ALL", visit=b, request_key="q1c-visit")
    with pytest.raises(ValidationError):  # or at no visit at all (credit)
        ledger.post(a.person, D("500"), "ALL", request_key="q1c-visit")
    assert Payment.objects.filter(request_key="q1c-visit").get().visit_id == a.pk


def test_credit_sent_again_for_a_visit_is_refused_but_a_paid_visit_retry_is_not(gelda):
    """Codex's reproduction: credit saved with a key, then the same key and amount pointed at a visit. A visit already
    paid in full leaves its payment as credit too: retrying that very page is still a retry."""
    a, b = _two_debts(gelda)
    credit = ledger.post(a.person, D("500"), "ALL", request_key="q1c-credit")
    assert credit.visit_id is None and credit.request_visit == 0
    with pytest.raises(ValidationError):  # changed intent: now for visit b
        ledger.post(a.person, D("500"), "ALL", visit=b, request_key="q1c-credit")
    clinic.price_and_pay(b, paid=D("5000"), request_key="q1c-full")  # b paid in full
    extra = ledger.post(b.person, D("300"), "ALL", visit=b, request_key="q1c-extra", confirm_duplicate=True)
    assert extra.visit_id is None and extra.request_visit == b.pk  # nothing left on b: it stays credit
    assert ledger.post(b.person, D("300"), "ALL", visit=b, request_key="q1c-extra") == extra  # a genuine retry
    with pytest.raises(ValidationError):
        ledger.post(b.person, D("300"), "ALL", visit=a, request_key="q1c-extra")
    with pytest.raises(ValidationError):
        ledger.post(b.person, D("300"), "ALL", request_key="q1c-extra")


def test_older_payments_without_the_asked_visit_keep_the_old_comparison(gelda):
    a, b = _two_debts(gelda)
    old = ledger.post(a.person, D("500"), "ALL", visit=a, request_key="q1c-legacy")
    Payment.all_objects.filter(pk=old.pk).update(request_visit=None)  # a row saved before this field existed
    assert ledger.post(a.person, D("500"), "ALL", visit=a, request_key="q1c-legacy") == old
    with pytest.raises(ValidationError):
        ledger.post(a.person, D("500"), "ALL", visit=b, request_key="q1c-legacy")


# ---------- Klinika visit: two past appointments, and the date changed after choosing one ----------

def test_two_appointments_yesterday_ask_which_one(case, client):
    p, doctor, _, today = case
    yesterday = today - timedelta(days=1)
    early, late = book(p, doctor, yesterday, 10), book(p, doctor, yesterday, 12)
    url, data = form(client, p, doctor, yesterday)
    assert data["booking"] == "auto"  # nothing today: no list on the page
    asked = client.post(url, data)
    assert asked.status_code == 200 and len(asked.context["choices"]) == 2  # asks, offers both of yesterday's
    assert not Visit.objects.filter(person=p, items__isnull=False).exists()
    chosen = next(value for value, label in asked.context["choices"] if label.startswith("12:00"))
    assert client.post(url, dict(data, booking=chosen)).status_code == 302
    early.refresh_from_db(), late.refresh_from_db()
    assert late.status == Visit.Status.DONE and early.status == Visit.Status.BOOKED
    assert early.appointments.get().status == Appointment.Status.PLANNED
    assert Visit.objects.filter(person=p).count() == 2  # no third visit


def test_a_date_changed_after_choosing_todays_appointment_asks_again(case, client):
    p, doctor, _, today = case
    yesterday = today - timedelta(days=1)
    todays, old = book(p, doctor, today, 15), book(p, doctor, yesterday, 9)
    url, data = form(client, p, doctor, today)
    assert data["booking"].startswith(f"{todays.appointments.get().pk}:")  # today's chosen by itself
    asked = client.post(url, dict(data, date=yesterday.isoformat()))
    assert asked.status_code == 200  # "Check the appointment": never saved onto today's booking
    assert [label for _v, label in asked.context["choices"]] == ["09:00 · " + str(doctor)]  # yesterday's list now
    todays.refresh_from_db(), old.refresh_from_db()
    assert todays.status == old.status == Visit.Status.BOOKED and not VisitItem.objects.exists()
    assert client.post(url, dict(data, date=yesterday.isoformat(), booking=asked.context["choices"][0][0])).status_code == 302
    old.refresh_from_db(), todays.refresh_from_db()
    assert old.status == Visit.Status.DONE and todays.status == Visit.Status.BOOKED


# ---------- saved doctor reports across months ----------

@pytest.fixture
def two_doctor_visit(django_user_model):
    from apps.clinic.models import Doctor

    own, a, b = (Doctor.objects.create(name=f"Sint {n}", order=i) for i, n in enumerate(("Own", "A", "B")))
    p = patient("Zana", own)  # 10% to her own doctor
    v = Visit.objects.create(person=p, status=Visit.Status.DONE, pricing=Visit.Pricing.CONFIRMED, currency="ALL",
                             date=date(2026, 10, 30), doctor=a)
    VisitItem.objects.create(visit=v, name="Mbushje", unit_price=D("1000"), doctor=a)
    VisitItem.objects.create(visit=v, name="Mbushje", unit_price=D("1000"), doctor=b)
    reception = django_user_model.objects.create_user("reception_q1c", password="x" * 12)
    owner = django_user_model.objects.create_superuser("owner_q1c", password="x" * 12)
    return own, a, b, p, v, reception, owner


def _saved(rep):
    rep.refresh_from_db()
    return rep.amount, rep.due_at_report, rep.terms, rep.status


@pytest.mark.parametrize("second_day", [date(2026, 11, 2), date(2026, 10, 31)], ids=["next_month", "same_day"])
def test_a_saved_report_stays_and_stays_confirmable_after_later_instalments(two_doctor_visit, second_day):
    own, a, b, p, v, reception, owner = two_doctor_visit
    ledger.post(p, D("501"), "ALL", visit=v, date=date(2026, 10, 31))  # 501 over two equal treatments: 251 + 250
    october = doctors_money(date(2026, 10, 1), date(2026, 10, 31))
    reports = [f3.report(d, own.pk, "ALL", None, reception, request_key=f"q1c-{d.pk}") for d in (a, b)]
    before = [_saved(r) for r in reports]
    ledger.post(p, D("501"), "ALL", visit=v, date=second_day, confirm_duplicate=True)  # the next instalment
    assert [_saved(r) for r in reports] == before  # the saved reports never move
    if second_day.month == 11:
        assert doctors_money(date(2026, 10, 1), date(2026, 10, 31))["rows"] == october["rows"]  # October stays
    for r in reports:  # and they can still be confirmed: their terms are still part of what is owed
        assert f3.confirm(r.pk, owner).status == DoctorPaymentReport.Status.CONFIRMED
    total = doctors_money()
    received = {row["doctor"]: row["received"].get("ALL") for row in total["rows"] if row["received"]}
    assert received == {a: D("501"), b: D("501")}  # the whole split, no lek lost
