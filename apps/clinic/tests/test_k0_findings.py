"""K0 findings from Codex's independent check (Kartela-Kontrolli.md A1–A4, A8) and the acceptance tests K03, K04,
K06, K07, F02 (Kartela-Provat.md). Each test failed before its fix."""

from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.clinic import services
from apps.clinic.models import Doctor, Receipt
from apps.finance.models import Payment
from apps.finance.services import doctors_money, visit_money
from apps.finance.tests.payment_page import klinika_check_and_save as save
from apps.people.models import Person
from apps.visits.models import Visit, VisitItem

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def staff(client, django_user_model):
    client.force_login(django_user_model.objects.create_user("reception", password="x" * 12))
    return client


@pytest.fixture
def gelda():
    return Doctor.objects.get(name="Gelda Lilo")


def waiting_visit(gelda, days_ago=4, currency="ALL", **item):
    person = services.new_patient(first_name="Arta")
    rows = [{"name": "Kurorë", "teeth": [11], "unit_price": None, **item}]
    return services.record_visit(person, rows=rows, doctor=gelda, currency=currency,
                                 date=timezone.localdate() - timedelta(days=days_ago))


def test_a1_k03_a_payment_taken_later_is_dated_the_day_it_is_taken_not_the_day_of_the_work(gelda):
    visit = waiting_visit(gelda)
    work_day = visit.date
    services.price_and_pay(visit, prices={visit.items.get().pk: D("10000")}, paid=D("3000"))
    payment = Payment.objects.get()
    visit.refresh_from_db()
    assert payment.date == timezone.localdate() and visit.date == work_day  # today's till, the work day unchanged
    assert visit_money(visit)["remaining"] == D("7000")


def test_a2_k04_the_same_payment_sent_twice_is_saved_once_two_real_ones_both_count(staff, gelda):
    visit = waiting_visit(gelda)
    item = visit.items.get()
    data = {"way": "items", f"price_{item.pk}": "10000", "method": "cash", "paid": "3000", "action": "pay",
            "request_key": "k-1"}
    url = reverse("clinic:price", args=[visit.pk])
    check = staff.post(url, data).content.decode()  # F1c review: Check first, then Save what was checked
    review = check.split('name="review" value="')[1].split('"')[0]
    assert Payment.objects.count() == 0
    saved = {**data, "review": review, "action": "save_payment"}
    assert staff.post(url, saved).status_code == 302
    assert staff.post(url, saved).status_code == 302  # the answer was lost and the phone sent it again
    assert Payment.objects.count() == 1
    warned = save(staff, url, {**data, "request_key": "k-2"})  # a second, real payment of the same amount: asked first (F1c)
    assert warned.status_code == 200 and Payment.objects.count() == 1
    assert save(staff, url, {**data, "request_key": "k-3"}, second=True).status_code == 302
    visit.refresh_from_db()
    assert Payment.objects.count() == 2 and visit_money(visit)["remaining"] == D("4000")


def test_a3_k07_a_visit_from_a_preventiv_is_worth_its_share_and_is_not_paid_by_the_preventiv():
    from apps.catalogue.models import Service
    from apps.quotations import services as quotes
    from apps.visits.services import plan_from_quotation

    person = Person.objects.create(international=True, first_name="Michele", preferred_language="it")
    version = quotes.create_quotation(person)
    quotes.add_service_line(version, Service.objects.get(name_en="Zirconia crown"), 2, visit_no=1)
    quotes.mark_sent(version)
    v1, v2 = plan_from_quotation(version)
    money = visit_money(v1)
    assert money["status"] == "unpaid" and money["paid"] == 0 and money["total"] == v1.share > 0
    assert v1.share + v2.share == v1.preventiv_total and v1.amount_currency == version.currency


@pytest.mark.parametrize("amount, currency, expected", [
    (D("0.01"), "EUR", [D("0.01"), D("0")]),
    (D("1"), "ALL", [D("1"), D("0")]),
    (D("1001"), "ALL", [D("501"), D("500")]),
    (D("-0.01"), "EUR", [D("-0.01"), D("0")]),  # a refund gives back exactly the parts the payment gave
])
def test_a4_f02_an_even_split_loses_no_cent_and_no_part_of_a_lek(gelda, amount, currency, expected):
    from apps.finance.services import split_amount

    eda = Doctor.objects.get(name="Eda Jemin")
    parts = split_amount(amount, {gelda: D("0.5"), eda: D("0.5")}, currency)
    assert sum(parts.values()) == amount and sorted(parts.values(), reverse=amount > 0) == expected


def test_a4_f02_doctors_money_adds_up_to_what_was_paid(gelda):
    eda = Doctor.objects.get(name="Eda Jemin")
    visit = waiting_visit(gelda, doctor=None)
    VisitItem.objects.create(visit=visit, name="Mbushje", unit_price=None, doctor=eda)
    services.price_and_pay(visit, agreed_total=D("1001"), shares={gelda: D("501"), eda: D("500")}, paid=D("1"))
    rows = {r["doctor"].pk: r["received"] for r in doctors_money()["rows"]}
    assert rows[gelda.pk] == {"ALL": D("1")} and eda.pk not in [k for k, v in rows.items() if v]


def test_a8_doctors_parts_in_lek_are_whole(gelda):
    eda = Doctor.objects.get(name="Eda Jemin")
    visit = waiting_visit(gelda)
    VisitItem.objects.create(visit=visit, name="Mbushje", unit_price=None, doctor=eda)
    with pytest.raises(Exception, match="whole numbers"):
        services.price_and_pay(visit, agreed_total=D("1000"), shares={gelda: D("600.50"), eda: D("399.50")})
    visit.refresh_from_db()
    assert visit.pricing == Visit.Pricing.AWAITING and not Receipt.objects.exists()


def _two_debts(gelda):
    a = waiting_visit(gelda, days_ago=9)
    services.price_and_pay(a, prices={a.items.get().pk: D("7000")})
    b = services.record_visit(a.person, rows=[{"name": "Mbushje", "teeth": [], "unit_price": D("5000")}], doctor=gelda,
                              currency="ALL", date=timezone.localdate() - timedelta(days=2), confirm=True)
    return a, b


def test_k06_one_payment_shared_between_two_visits(staff, gelda):
    a, b = _two_debts(gelda)
    url = reverse("clinic:pay_debts", args=[a.person.pk])
    page = staff.get(url).content.decode()
    assert "7.000" in page and "5.000" in page
    data = {"method": "cash", "request_key": "d-1", f"pay_{a.pk}": "7000", f"pay_{b.pk}": "2000", "total_ALL": "9000"}
    response = save(staff, url, data)
    assert response.status_code == 302
    a.refresh_from_db()
    assert (visit_money(a)["remaining"], visit_money(b)["remaining"]) == (D("0"), D("3000"))
    assert save(staff, url, data).status_code in (200, 302)  # sent again with the same key: nothing new
    assert Payment.objects.count() == 2  # sent twice, saved once


def test_k06_a_wrong_line_saves_nothing(staff, gelda):
    a, b = _two_debts(gelda)
    response = staff.post(reverse("clinic:pay_debts", args=[a.person.pk]),
                          {"method": "cash", "request_key": "d-2", f"pay_{a.pk}": "7000", f"pay_{b.pk}": "6000"})
    assert response.status_code == 200 and not Payment.objects.exists()  # 6.000 is more than the 5.000 left


@pytest.mark.django_db(transaction=True)
def test_k04_simultaneous_retries_share_one_payment():
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    from django.db import connections

    visit = waiting_visit(Doctor.objects.create(name="Sample Parallel"))
    item_id = visit.items.get().pk
    ready = Barrier(2, timeout=15)

    def submit():
        try:
            copy = Visit.objects.get(pk=visit.pk)
            ready.wait()
            return services.price_and_pay(copy, prices={item_id: D("10000")}, paid=D("3000"),
                                          request_key="same-press").pk
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        first, second = [pool.submit(submit) for _ in range(2)]
        assert first.result() == second.result()
    visit.refresh_from_db()
    assert Payment.objects.filter(request_key="same-press").count() == 1
    assert visit_money(visit)["remaining"] == D("7000")
