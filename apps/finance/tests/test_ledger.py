"""F1a (owner's decisions, 2026-12-13): balances per currency, cross-currency payments at a confirmed frozen rate,
credit kept until used and counted once, duplicate warning, request key, closed days never change, credit returns,
approximate total never guessed. Synthetic patients and fixed dates (docs/kartela/F1.md scenarios)."""

import threading
from datetime import date
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.db import connection
from django.urls import reverse

from apps.core.models import ClinicSettings, ExchangeRate
from apps.finance import ledger, services
from apps.finance.models import CreditUse, DayClose, Payment
from apps.people.models import Person
from apps.visits.models import Visit, VisitItem

pytestmark = pytest.mark.django_db
D = Decimal
DAY = date(2026, 3, 10)


@pytest.fixture
def arta():
    ExchangeRate.objects.create(all_per_eur=D("100"))
    return Person.objects.create(first_name="Arta", last_name="Sintetike")


def visit(person, price, currency="EUR", pricing=Visit.Pricing.CONFIRMED):
    v = Visit.objects.create(person=person, status=Visit.Status.DONE, date=DAY, pricing=pricing, currency=currency)
    VisitItem.objects.create(visit=v, name="Trajtim", unit_price=price)
    return v


def received(day=DAY):
    """Money received that day per currency, as Finances counts it: Payment rows only (never credit uses)."""
    out = {}
    for p in Payment.objects.filter(date=day, status=Payment.Status.PAID):
        out[p.currency] = out.get(p.currency, D("0")) + (-p.amount if p.kind == Payment.Kind.REFUND else p.amount)
    return out


def test_700_for_600_is_100_credit_and_no_second_income_when_used(arta):
    first = visit(arta, D("600"))
    plan = ledger.preview(arta, D("700"), "EUR", first)
    assert (plan["to_visit"], plan["from_payment"], plan["credit"]) == (D("600"), D("600"), D("100"))
    ledger.post(arta, D("700"), "EUR", visit=first, date=DAY)
    assert services.visit_money(first)["status"] == "paid"
    assert ledger.credit(arta) == {"EUR": D("100")} and received() == {"EUR": D("700")}

    second = visit(arta, D("250"))
    ledger.use_credit(arta, second)
    assert ledger.credit(arta) == {} and services.visit_money(second)["remaining"] == D("150")
    assert received() == {"EUR": D("700")}  # using credit is not money received again
    assert ledger.balances(arta)["EUR"] == {"total": D("850"), "paid": D("700"), "remaining": D("150"), "credit": D("0"),
                                           "planned": D("0"), "prepaid": D("0")}  # K1a recheck: planned apart


def test_a_deposit_stays_credit_until_it_is_used(arta):
    ledger.post(arta, D("200"), "EUR", date=DAY)  # no visit yet
    later = visit(arta, D("600"))
    assert services.visit_money(later)["remaining"] == D("600") and ledger.credit(arta) == {"EUR": D("200")}
    ledger.use_credit(arta, later)
    assert services.visit_money(later)["remaining"] == D("400") and CreditUse.objects.count() == 1


def test_another_currency_needs_a_typed_rate_and_freezes_both_amounts(arta):
    lek = visit(arta, D("60000"), "ALL")
    assert ledger.preview(arta, D("500"), "EUR", lek)["needs_rate"]
    with pytest.raises(ValidationError):
        ledger.post(arta, D("500"), "EUR", visit=lek, date=DAY)  # never a guessed rate
    payment = ledger.post(arta, D("500"), "EUR", visit=lek, applied_rate=D("100"), date=DAY)
    assert (payment.applied_amount, payment.applied_from, payment.applied_rate) == (D("50000"), D("500"), D("100"))
    ExchangeRate.objects.create(all_per_eur=D("120"))  # a later rate changes nothing already posted
    assert services.visit_money(lek)["remaining"] == D("10000")
    usd = ledger.post(arta, D("100"), "USD", date=DAY)  # dollars: credit in USD, no euro value guessed
    assert usd.amount_eur is None and ledger.credit(arta) == {"USD": D("100")}


def test_balances_stay_apart_and_the_combined_total_is_only_approximate(arta):
    visit(arta, D("600"))
    visit(arta, D("10000"), "ALL")
    rows = ledger.balances(arta)
    assert set(rows) == {"EUR", "ALL"}
    assert ledger.approx_total(rows, "EUR") == D("700.00") and ledger.approx_total(rows, "ALL") == D("70000")
    ledger.post(arta, D("50"), "USD", date=DAY)
    assert ledger.approx_total(ledger.balances(arta), "EUR") is None  # a dollar rate is not kept: no guess
    settings = ClinicSettings.get()
    settings.display_currency = "ALL"
    settings.save()


def test_the_same_amount_within_ten_minutes_asks_and_the_same_press_is_saved_once(arta):
    v = visit(arta, D("10000"), "ALL")
    ledger.post(arta, D("3000"), "ALL", visit=v, date=DAY, request_key="press-1")
    assert ledger.post(arta, D("3000"), "ALL", visit=v, date=DAY, request_key="press-1").pk  # same press: once
    assert Payment.objects.count() == 1
    with pytest.raises(ledger.Duplicate):
        ledger.post(arta, D("3000"), "ALL", visit=v, date=DAY, request_key="press-2")
    ledger.post(arta, D("3000"), "ALL", visit=v, date=DAY, request_key="press-2", confirm_duplicate=True)
    assert Payment.objects.count() == 2 and services.visit_money(v)["remaining"] == D("4000")


def test_a_closed_day_never_changes(arta, django_user_model):
    owner = django_user_model.objects.create_superuser("owner", password="x" * 12)
    v = visit(arta, D("10000"), "ALL")
    cash = ledger.post(arta, D("3000"), "ALL", visit=v, date=DAY)
    ledger.post(arta, D("2000"), "ALL", visit=v, date=DAY, method=Payment.Method.CARD, confirm_duplicate=True)
    with pytest.raises(ValidationError):
        ledger.close_day(DAY, {"ALL": D("2500")}, user=owner)  # a difference needs its reason
    closed = ledger.close_day(DAY, {"ALL": D("2500")}, user=owner, note="500 given as change by mistake")
    assert closed.totals["ALL"] == {"opening": "0", "cash_in": "3000.00", "cash_out": "0", "expenses": "0", "card": "2000.00",
                                     "transfer": "0", "other": "0", "corrections": "0", "expected": "3000.00", "counted": "2500",
                                     "difference": "-500.00"}
    with pytest.raises(ValidationError):
        ledger.close_day(DAY, {"ALL": D("3000")}, user=owner)  # once per day
    cash.amount = D("1")
    with pytest.raises(ValidationError):
        cash.save()  # a posted payment of a closed day cannot change
    with pytest.raises(ValidationError):
        ledger.post(arta, D("100"), "ALL", date=DAY)  # nor can a new one be dated into it
    with pytest.raises(ValidationError):
        closed.delete()
    assert ledger.opening(date(2026, 3, 11)) == {"ALL": D("2500")}  # the next day starts from what was counted


def test_unused_credit_goes_back_only_by_an_administrator_and_never_more(arta, django_user_model):
    staff = django_user_model.objects.create_user("reception", password="x" * 12)
    admin = django_user_model.objects.create_user("admin", password="x" * 12, is_staff=True)
    deposit = ledger.post(arta, D("200"), "EUR", date=DAY)
    with pytest.raises(ValidationError):
        ledger.return_credit(deposit, D("50"), user=admin, note="moving abroad")  # ID9: an Admin without the privilege
    from apps.accounts import privileges

    privileges.grant(admin, ["refunds"])
    with pytest.raises(ValidationError):
        ledger.return_credit(deposit, D("50"), user=staff, note="moving abroad")
    with pytest.raises(ValidationError):
        ledger.return_credit(deposit, D("250"), user=admin, note="moving abroad")
    with pytest.raises(ValidationError):
        ledger.return_credit(deposit, D("50"), user=admin)  # F1b: the reason is required
    back = ledger.return_credit(deposit, D("50"), user=admin, note="moving abroad")
    assert back.kind == Payment.Kind.REFUND and back.refund_of == deposit and ledger.credit(arta) == {"EUR": D("150")}


def test_use_credit_from_the_visits_tab(client, arta, django_user_model):
    client.force_login(django_user_model.objects.create_superuser("owner", password="x" * 12))
    ledger.post(arta, D("100"), "EUR", date=DAY)
    v = visit(arta, D("300"))
    page = client.get(reverse("people:detail", args=[arta.pk]), {"tab": "visits"}).content.decode()
    assert reverse("finance:use_credit", args=[v.pk]) in page and "Credit, not used yet" in page
    client.post(reverse("finance:use_credit", args=[v.pk]))
    assert services.visit_money(v)["remaining"] == D("200")
    assert client.get(reverse("finance:day_close"), {"day": "2026-03-10"}).status_code == 200


@pytest.mark.django_db(transaction=True)
def test_two_desks_paying_one_visit_at_once_never_pay_it_twice():
    """Two real connections post the full remaining amount at the same moment: the visit row lock makes the second
    see the first, so it goes to credit instead of being counted twice on the visit."""
    ExchangeRate.objects.create(all_per_eur=D("100"))
    person = Person.objects.create(first_name="Paralel")
    v = visit(person, D("10000"), "ALL")
    errors, barrier = [], threading.Barrier(2)

    def desk(key):
        try:
            barrier.wait()
            ledger.post(person, D("10000"), "ALL", visit=v, date=DAY, request_key=key, confirm_duplicate=True)
        except Exception as exc:  # noqa: BLE001 (reported below)
            errors.append(exc)
        finally:
            connection.close()

    threads = [threading.Thread(target=desk, args=(f"desk-{n}",)) for n in (1, 2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert not errors, errors
    assert services.visit_money(v) == {"status": "paid", "total": D("10000"), "paid": D("10000"), "remaining": D("0")}
    assert ledger.credit(person) == {"ALL": D("10000")} and Payment.objects.count() == 2
