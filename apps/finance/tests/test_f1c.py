"""F1c (docs/kartela/F1.md §9, DOREZIMI F1c): Klinika's payments through the same ledger as the payment page (patient
lock, 10-minute look-alike warning confirmed for exactly what was warned, a page key bound to its patient), native
EUR/ALL/USD signed receipts that agree in Finances, Received, the CSV and the day close (a missing rate never shows 0),
cash costs in the drawer only when marked so and never changing a closed day, and support's corrections of a still
open day landing on that day. Synthetic data, fixed dates."""

import csv
import io
from datetime import date
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.urls import reverse
from django.utils import timezone

from apps.clinic import services as clinic
from apps.clinic.models import Doctor
from apps.core.models import ExchangeRate
from apps.finance import ledger, services
from apps.finance.models import ClinicCost, CostMethod, Expense, Payment
from apps.finance.tests.payment_page import hidden, klinika_check_and_save as save
from apps.people.models import Person
from apps.visits.models import Visit, VisitItem

pytestmark = pytest.mark.django_db
D = Decimal
DAY, NEXT = date(2026, 3, 10), date(2026, 3, 11)


@pytest.fixture
def arta():
    ExchangeRate.objects.create(all_per_eur=D("100"))
    return Person.objects.create(first_name="Arta", last_name="Sintetike")


@pytest.fixture
def owner(django_user_model):
    return django_user_model.objects.create_superuser("owner", password="x" * 12)


@pytest.fixture
def desk(client, django_user_model):
    client.force_login(django_user_model.objects.create_user("reception", password="x" * 12))
    return client


def visit(person, price, currency="ALL", pricing=Visit.Pricing.CONFIRMED, day=DAY):
    v = Visit.objects.create(person=person, status=Visit.Status.DONE, date=day, pricing=pricing, currency=currency)
    VisitItem.objects.create(visit=v, name="Trajtim", unit_price=price)
    return v


def waiting(person):
    return clinic.record_visit(person, rows=[{"name": "Kurorë", "unit_price": None}],
                               doctor=Doctor.objects.get(name="Gelda Lilo"), currency="ALL", date=DAY)


# ---------- 1. Klinika through the ledger ----------

def test_price_and_pay_posts_through_the_ledger_and_warns_a_look_alike(arta):
    v = waiting(arta)
    item = v.items.get().pk
    clinic.price_and_pay(v, prices={item: D("10000")}, paid=D("3000"), request_key="k-1")
    first = Payment.objects.get()
    assert (first.applied_amount, first.applied_from, first.kind) == (D("3000"), D("3000"), Payment.Kind.PAYMENT)
    assert clinic.price_and_pay(v, reprice=False, paid=D("3000"), request_key="k-1")  # the same press: once
    with pytest.raises(ledger.Duplicate):  # another press, same amount, minutes later: asked, nothing saved
        clinic.price_and_pay(v, reprice=False, paid=D("3000"), request_key="k-2")
    assert Payment.objects.count() == 1
    clinic.price_and_pay(v, reprice=False, paid=D("3000"), request_key="k-3", confirm_duplicate=True)
    v.refresh_from_db()
    assert services.visit_money(v)["remaining"] == D("4000")


def test_a_refused_payment_saves_no_new_total_either(arta):
    v = waiting(arta)
    clinic.price_and_pay(v, prices={v.items.get().pk: D("10000")}, paid=D("2000"))
    v2 = waiting(arta)
    with pytest.raises(ledger.Duplicate):
        clinic.price_and_pay(v2, prices={v2.items.get().pk: D("8000")}, paid=D("2000"))
    v2.refresh_from_db()
    assert v2.pricing == Visit.Pricing.AWAITING and v2.items.get().unit_price is None  # all or nothing


def test_a_page_key_is_bound_to_its_patient_and_visit(arta):
    other = Person.objects.create(first_name="Besa", last_name="Sintetike")
    v, w = waiting(arta), waiting(other)
    clinic.price_and_pay(v, prices={v.items.get().pk: D("10000")}, paid=D("1000"), request_key="page-1")
    with pytest.raises(ValidationError):  # replayed for someone else: never answered with Arta's payment
        clinic.price_and_pay(w, prices={w.items.get().pk: D("5000")}, paid=D("1000"), request_key="page-1")
    with pytest.raises(ValidationError):
        ledger.post(other, D("1000"), "ALL", request_key="page-1")  # an unallocated deposit too
    v3 = waiting(arta)
    with pytest.raises(ValidationError):  # the same patient, another visit
        clinic.price_and_pay(v3, prices={v3.items.get().pk: D("5000")}, paid=D("1000"), request_key="page-1")
    assert Payment.objects.count() == 1


def test_the_price_page_confirms_only_the_warned_payment(desk, arta):
    v = waiting(arta)
    clinic.price_and_pay(v, prices={v.items.get().pk: D("10000")}, paid=D("3000"))
    url = reverse("clinic:price", args=[v.pk])
    data = {"way": "items", "method": "cash", "paid": "3000", "action": "pay", "request_key": "p-2"}
    warned = desk.post(url, data)  # the check shows the look-alike warning
    token, review = hidden(warned.content.decode(), "second"), hidden(warned.content.decode(), "review")
    assert warned.status_code == 200 and token and Payment.objects.count() == 1
    assert not ledger.second_ok(token, arta, [(v.pk, D("4000"), "ALL")])  # another amount
    assert not ledger.second_ok(token, Person.objects.create(first_name="Besa"), [(v.pk, D("3000"), "ALL")])
    saved = {**data, "review": review, "action": "save_payment"}
    assert desk.post(url, saved).status_code == 200  # Save without the box: asked again
    assert desk.post(url, {**saved, "second": "forged"}).status_code == 200
    assert Payment.objects.count() == 1
    assert desk.post(url, {**saved, "second": token}).status_code == 302
    assert Payment.objects.count() == 2


def test_pay_visits_splits_through_the_ledger_once(desk, arta):
    a, b = visit(arta, D("8000")), visit(arta, D("6000"))
    made = clinic.pay_visits(arta, {a: D("3000"), b: D("3000")}, request_key="s-1")  # equal lines: no self-warning
    assert [p.applied_amount for p in made] == [D("3000"), D("3000")]
    assert clinic.pay_visits(arta, {a: D("3000"), b: D("3000")}, request_key="s-1") == made  # retry
    with pytest.raises(ledger.Duplicate):  # a new press with a line seen minutes ago: the whole split asks first
        clinic.pay_visits(arta, {a: D("3000"), b: D("1000")}, request_key="s-2")
    other = Person.objects.create(first_name="Besa")
    with pytest.raises(ValidationError):
        clinic.pay_visits(other, {}, request_key="s-1")
    url = reverse("clinic:pay_debts", args=[arta.pk])
    data = {"method": "cash", "request_key": "s-3", f"pay_{a.pk}": "3000"}
    assert save(desk, url, data).status_code == 200 and Payment.objects.count() == 2  # warned, nothing saved
    assert save(desk, url, data, second=True).status_code == 302
    assert services.visit_money(a)["remaining"] == D("2000")


def test_the_payment_page_review_is_bound_to_its_patient(desk, arta):
    other = Person.objects.create(first_name="Besa")
    data = {"amount": "50", "currency": "EUR", "method": "cash"}
    check = desk.post(reverse("finance:payment_create", args=[arta.pk]), data).content.decode()
    replay = {**data, "request_key": hidden(check, "request_key"), "review": hidden(check, "review"), "confirm": "1"}
    desk.post(reverse("finance:payment_create", args=[other.pk]), replay)  # Arta's reviewed deposit, on Besa's page
    assert not Payment.objects.exists()


# ---------- 2. One count of the money received, each currency apart ----------

def csv_by_currency(text):
    out = {}
    for row in csv.DictReader(io.StringIO(text.lstrip("﻿")), delimiter=";"):
        if row["type"] in {str(label) for label in dict(Payment.Kind.choices).values()}:
            out[row["currency"]] = out.get(row["currency"], D("0")) + D(row["signed_amount"])
    return out


def test_received_agrees_in_finances_csv_and_the_close(arta, owner):
    eur = visit(arta, D("600"), "EUR")
    ledger.post(arta, D("700"), "EUR", visit=eur, date=DAY)  # €100 credit, counted once today
    ledger.post(arta, D("10000"), "ALL", method="card", date=DAY)
    wrong = ledger.post(arta, D("2000"), "ALL", date=DAY, confirm_duplicate=True)
    ledger.correct(wrong, reason="wrong patient", by="Bergi")  # DAY still open: reversed on DAY itself
    ledger.post(arta, D("100"), "USD", date=DAY)  # no euro rate is kept for dollars
    Payment.objects.create(person=arta, kind=Payment.Kind.REFUND, amount=D("30"), currency="EUR", date=DAY,
                           refund_of=Payment.objects.get(currency="EUR"))  # €30 of the credit given back in cash
    expected = {"ALL": D("10000"), "EUR": D("670"), "USD": D("100")}

    received = ledger.received(services.paid_in(DAY, DAY))
    totals = ledger.day_totals(DAY)
    close = {cur: t["cash_in"] - t["cash_out"] + t["card"] + t["transfer"] + t["other"] + t["corrections"]
             for cur, t in totals.items()}
    data = services.clinic_overview("custom", DAY, DAY)
    assert received == expected == close == data["received_by"] == csv_by_currency(services.export_csv(DAY, DAY))
    assert data["received"] is None and data["net"] is None  # not a euro total that silently drops $100
    assert data["no_rate"] == {"USD": D("100")} and data["received_approx"] is None
    usd_row = next(r for r in csv.reader(io.StringIO(services.export_csv(DAY, DAY)), delimiter=";") if "USD" in r)
    assert usd_row[6] == "" and usd_row[7] == "100.00"  # value_eur empty, never 0.00


def test_who_owes_is_counted_per_currency_from_the_ledger(arta):
    from apps.people.services import make_patient

    make_patient(arta)
    visit(arta, D("1000"), "EUR")
    ledger.post(arta, D("10000"), "ALL", date=DAY)  # credit in lek does not pay a euro visit by itself
    data = services.clinic_overview("all")
    assert data["outstanding"] == {"EUR": D("1000")}
    assert data["owing"][0]["owes"] == {"EUR": D("1000")} and data["outstanding_approx"] == D("1000.00")


# ---------- 3. Cash costs and the drawer ----------

def cost(**kw):
    return ClinicCost.objects.create(date=DAY, kind="Taksi", amount=D("2000"), currency="ALL", **kw)


def test_only_costs_paid_in_cash_by_the_clinic_leave_the_drawer_once(arta, owner):
    ledger.post(arta, D("25000"), "ALL", date=DAY)
    cost(method=CostMethod.CASH)
    cost()  # older row: method not recorded, stays unknown and out of the drawer
    cost(method=CostMethod.CARD)
    base = dict(person=arta, category="transfer", amount=D("1500"), currency="ALL", date=DAY, method=CostMethod.CASH)
    Expense.objects.create(**base)
    Expense.objects.create(**{**base, "paid_by": Expense.PaidBy.PATIENT})
    Expense.objects.create(**{**base, "status": Expense.Status.PLANNED})
    Expense.objects.create(**{**base, "archived_at": timezone.now()})
    assert ledger.day_totals(DAY)["ALL"]["expenses"] == D("3500")
    closed = ledger.close_day(DAY, {"ALL": D("21500")}, user=owner)
    assert D(closed.totals["ALL"]["expected"]) == 21500 and D(closed.totals["ALL"]["difference"]) == 0
    assert ClinicCost.objects.filter(method="").count() == 1  # history kept unknown


def refused(row, **changes):
    row.refresh_from_db()
    for name, value in changes.items():
        setattr(row, name, value)
    with pytest.raises(ValidationError):
        row.save()


def test_a_closed_day_keeps_its_cash_costs(arta, owner):
    ledger.post(arta, D("5000"), "ALL", date=DAY)
    taxi = cost(method=CostMethod.CASH)
    card = cost(method=CostMethod.CARD)
    assert D(ledger.close_day(DAY, {"ALL": D("3000")}, user=owner).totals["ALL"]["difference"]) == 0
    refused(taxi, amount=D("1"))
    refused(taxi, date=NEXT)  # moved out of the closed day
    refused(taxi, method=CostMethod.CARD)
    refused(card, method=CostMethod.CASH)
    taxi.refresh_from_db()
    with pytest.raises(ValidationError):
        taxi.archive()
    with pytest.raises(ValidationError):  # a new cash cost dated a closed day
        cost(method=CostMethod.CASH)
    cost(method=CostMethod.TRANSFER)  # not cash: the close is unchanged, allowed
    taxi.refresh_from_db()
    taxi.description = "receipt found"
    taxi.save()  # not about the cash
    moved = ClinicCost.objects.create(date=NEXT, kind="Ujë", amount=D("500"), currency="ALL", method=CostMethod.CASH)
    moved.date = DAY
    with pytest.raises(ValidationError):  # moved into the closed day
        moved.save()


def test_the_cost_pages_say_the_day_is_closed(client, owner, arta):
    client.force_login(owner)
    taxi = cost(method=CostMethod.CASH)
    ledger.post(arta, D("5000"), "ALL", date=DAY)
    ledger.close_day(DAY, {"ALL": D("3000")}, user=owner)
    response = client.post(reverse("finance:cost_edit", args=[taxi.pk]), {
        "date": "2026-03-10", "kind": "Taksi", "amount": "2500", "currency": "ALL", "method": "cash"})
    assert response.status_code == 200 and "That day is closed" in response.content.decode()
    client.post(reverse("finance:cost_edit", args=[taxi.pk]), {"archive": "1"})
    taxi.refresh_from_db()
    assert taxi.amount == D("2000") and taxi.archived_at is None


# ---------- cross-day corrections ----------

def test_a_correction_of_a_still_open_day_lands_on_that_day(arta, owner):
    typo = ledger.post(arta, D("50000"), "ALL", date=DAY)
    reversal, new = ledger.correct(typo, reason="typo", by="Bergi", amount=D("5000"))
    assert reversal.date == new.date == DAY and ledger.day_totals(DAY)["ALL"]["corrections"] == D("0")
    assert D(ledger.close_day(DAY, {"ALL": D("5000")}, user=owner).totals["ALL"]["difference"]) == 0
    late = ledger.post(arta, D("700"), "ALL", date=NEXT)
    ledger.close_day(NEXT, {"ALL": D("5700")}, user=owner)
    reversal, _new = ledger.correct(late, reason="typo", by="Bergi")  # its day closed: today, under Corrections
    assert reversal.date == timezone.localdate() > NEXT
    assert ledger.day_totals(timezone.localdate())["ALL"]["corrections"] == D("-700")
