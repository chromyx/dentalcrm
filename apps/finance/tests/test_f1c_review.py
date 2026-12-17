"""F1c review (Codex's browser retest of 13 Dec 2026, Claude_F1c_retest.md): Klinika → Pay what is owed must not lose
the amount received (€700 typed, €600 owed), must post what the total says (a line edited to €90 under a €100 total),
and must refuse the whole split when another desk paid one of its visits; dated today; days close in order from a safe
start. Since 2026-12-17 (owner) one press saves; the Check, then Save only what was checked, remains for a look-alike
payment of the last 10 minutes, so these tests make one first ("earlier"). Synthetic data, fixed dates."""

from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.urls import reverse
from django.utils import timezone

from apps.clinic import services as clinic
from apps.clinic.models import Receipt
from apps.finance import ledger
from apps.finance.models import ClinicCost, CostMethod, Payment
from apps.finance.services import visit_money
from apps.finance.tests.payment_page import hidden, klinika_check_and_save as save
from apps.finance.tests.test_f1c import arta, desk, owner, visit, waiting  # noqa: F401  (fixtures)
from apps.visits.models import Visit

pytestmark = pytest.mark.django_db
D = Decimal
D1, D2, D3 = date(2026, 3, 10), date(2026, 3, 11), date(2026, 3, 12)


def debts(client, person, **data):
    return client.post(reverse("clinic:pay_debts", args=[person.pk]), {"method": "cash", "request_key": "r-1", **data})


def text(response):
    return response.content.decode()


# ---------- 1. more than is owed ----------

def test_more_than_is_owed_is_refused_and_sent_to_the_money_tab(desk, arta):
    v = visit(arta, D("600"), "EUR")
    response = debts(desk, arta, total_EUR="700", **{f"pay_{v.pk}": "600"})  # the page fills 600, 100 would be lost
    assert response.status_code == 200 and not hidden(text(response), "review")
    assert "Money tab" in text(response) and not Payment.objects.exists()


# ---------- 2. the lines must add up to the amount received ----------

def test_lines_that_do_not_add_up_to_the_amount_received_are_refused(desk, arta):
    v = visit(arta, D("600"), "EUR")
    response = debts(desk, arta, total_EUR="100", **{f"pay_{v.pk}": "90"})
    assert response.status_code == 200 and not hidden(text(response), "review") and not Payment.objects.exists()
    assert save(desk, reverse("clinic:pay_debts", args=[arta.pk]),
                {"method": "cash", f"pay_{v.pk}": "90"}).status_code == 302  # no total typed: the lines alone
    assert Payment.objects.get().amount == D("90")


# ---------- 3. another desk paid meanwhile ----------

def test_a_line_for_a_visit_paid_meanwhile_refuses_the_whole_split(desk, arta):
    v, w = visit(arta, D("600"), "EUR"), visit(arta, D("200"), "EUR")
    other = ledger.post(arta, D("600"), "EUR", visit=v)  # another desk, before this one pressed anything
    response = debts(desk, arta, total_EUR="700", **{f"pay_{v.pk}": "600", f"pay_{w.pk}": "100"})
    assert response.status_code == 200 and v.label in text(response)
    assert list(Payment.objects.all()) == [other] and visit_money(w)["remaining"] == D("200")


def test_a_payment_between_check_and_save_refuses_the_save_and_shows_a_new_check(desk, arta):
    v, w = visit(arta, D("600"), "EUR"), visit(arta, D("300"), "EUR")
    earlier = ledger.post(arta, D("100"), "EUR", visit=w)  # a look-alike: this press stops at the check
    data = {"method": "cash", "request_key": "r-2", "total_EUR": "700", f"pay_{v.pk}": "600", f"pay_{w.pk}": "100"}
    url = reverse("clinic:pay_debts", args=[arta.pk])
    review = hidden(text(desk.post(url, data)), "review")
    assert review and list(Payment.objects.all()) == [earlier]  # the check posts nothing
    other = ledger.post(arta, D("600"), "EUR", visit=v)
    response = desk.post(url, {**data, "review": review, "action": "save_payment"})
    assert response.status_code == 200 and set(Payment.objects.all()) == {earlier, other}
    assert v.label in text(response) and not hidden(text(response), "review")  # refused at once, nothing to save


def test_save_posts_only_the_checked_lines(desk, arta):
    v = visit(arta, D("600"), "EUR")
    earlier = ledger.post(arta, D("100"), "EUR", visit=v)
    url = reverse("clinic:pay_debts", args=[arta.pk])
    data = {"method": "cash", "request_key": "r-3", f"pay_{v.pk}": "100"}
    check = text(desk.post(url, data))
    review, second = hidden(check, "review"), hidden(check, "second")
    for changed in ({f"pay_{v.pk}": "200"}, {"method": "card"}, {"request_key": "r-4"}):
        assert desk.post(url, {**data, **changed, "review": review, "second": second, "action": "save_payment"}).status_code == 200
    assert desk.post(url, {**data, "review": "forged", "second": second, "action": "save_payment"}).status_code == 200
    assert list(Payment.objects.all()) == [earlier]
    assert desk.post(url, {**data, "review": review, "second": second, "action": "save_payment"}).status_code == 302
    assert desk.post(url, {**data, "review": review, "second": second, "action": "save_payment"}).status_code == 302  # a lost answer
    payment = Payment.objects.exclude(pk=earlier.pk).get()
    assert (payment.amount, payment.method, payment.date) == (D("100"), "cash", timezone.localdate())


def test_the_review_is_bound_to_its_patient(desk, arta):
    from apps.people.models import Person

    besa = Person.objects.create(first_name="Besa", last_name="Sintetike")
    v, w = visit(arta, D("600"), "EUR"), visit(besa, D("600"), "EUR")
    earlier = ledger.post(arta, D("100"), "EUR", visit=v)
    review = hidden(text(debts(desk, arta, **{f"pay_{v.pk}": "100"})), "review")
    assert review
    debts(desk, besa, **{f"pay_{v.pk}": "100"}, review=review, action="save_payment")  # Arta's check on Besa's page
    debts(desk, besa, **{f"pay_{w.pk}": "100"}, review=review, action="save_payment")
    assert list(Payment.objects.all()) == [earlier]


def test_a_clinic_payment_is_dated_today_whatever_the_page_sends(desk, arta):
    v = visit(arta, D("600"), "EUR", day=D1)
    save(desk, reverse("clinic:pay_debts", args=[arta.pk]), {"method": "cash", "date": "2026-01-01", f"pay_{v.pk}": "50"})
    assert Payment.objects.get().date == timezone.localdate()
    v.refresh_from_db()
    assert v.date == D1  # the service date stays the visit's own


# ---------- the price page: one press; Check, then Save only for a look-alike ----------

def test_one_press_on_the_price_page_confirms_the_total_and_saves_the_payment(desk, arta):
    v = waiting(arta)
    url = reverse("clinic:price", args=[v.pk])
    data = {"way": "items", "method": "cash", "action": "pay", f"price_{v.items.get().pk}": "10000", "paid": "3000",
            "request_key": "c-0"}
    assert desk.post(url, data).status_code == 302
    v.refresh_from_db()
    assert v.pricing == Visit.Pricing.CONFIRMED and visit_money(v)["remaining"] == D("7000") and Receipt.objects.exists()


def test_the_price_check_saves_nothing_not_even_the_total(desk, arta):
    v = waiting(arta)
    earlier = ledger.post(arta, D("3000"), v.amount_currency)  # the same amount minutes ago: this press is checked
    url = reverse("clinic:price", args=[v.pk])
    data = {"way": "items", "method": "cash", "action": "pay", f"price_{v.items.get().pk}": "10000", "paid": "3000",
            "request_key": "c-1"}
    check = desk.post(url, data)
    v.refresh_from_db()
    assert hidden(text(check), "review") and v.pricing == Visit.Pricing.AWAITING and list(Payment.objects.all()) == [earlier]
    assert not Receipt.objects.exists()
    assert desk.post(url, {**data, "review": hidden(text(check), "review"), "second": hidden(text(check), "second"),
                           "action": "save_payment"}).status_code == 302
    v.refresh_from_db()
    assert v.pricing == Visit.Pricing.CONFIRMED and visit_money(v)["remaining"] == D("7000")


def test_the_price_page_refuses_a_save_when_the_visit_was_paid_meanwhile(desk, arta):
    v = visit(arta, D("10000"))  # confirmed: the desk only takes the payment
    earlier = ledger.post(arta, D("3000"), "ALL", visit=v)
    url = reverse("clinic:price", args=[v.pk])
    data = {"way": "items", "method": "cash", "action": "pay", "paid": "3000", "request_key": "c-2"}
    review = hidden(text(desk.post(url, data)), "review")
    other = ledger.post(arta, D("7000"), "ALL", visit=v)
    response = desk.post(url, {**data, "review": review, "action": "save_payment"})
    assert response.status_code == 200 and set(Payment.objects.all()) == {earlier, other}


def test_a_service_called_with_an_old_plan_saves_nothing(arta):
    v = waiting(arta)
    item = v.items.get().pk
    check = clinic.price_and_pay(v, prices={item: D("10000")}, paid=D("3000"), dry_run=True)
    assert D(check["plan"]["left"]) == D("10000") and not check["duplicate"]
    with pytest.raises(ledger.Changed):
        clinic.price_and_pay(v, prices={item: D("9000")}, paid=D("3000"), expect=check["plan"])
    v.refresh_from_db()
    assert v.pricing == Visit.Pricing.AWAITING and not Payment.objects.exists()  # all or nothing


# ---------- ordered closes, a safe start, no backdating behind a close ----------

def test_days_close_in_order_from_a_safe_start(arta, owner):
    ledger.post(arta, D("500"), "ALL", date=D1 - timedelta(days=30))  # history before the drawer started
    ledger.post(arta, D("700"), "ALL", date=D2, confirm_duplicate=True)
    ledger.close_day(D1, {}, user=owner)  # the first close may be any day: older days need no close
    with pytest.raises(ValidationError, match="11.03.2026"):
        ledger.close_day(D3, {}, user=owner)  # D2 has cash that is in no close yet
    ledger.close_day(D2, {"ALL": D("700")}, user=owner)
    ledger.close_day(D3, {"ALL": D("700")}, user=owner)
    with pytest.raises(ValidationError):
        ledger.close_day(D1, {}, user=owner)  # already closed
    with pytest.raises(ValidationError):
        ledger.close_day(timezone.localdate() + timedelta(days=1), {}, user=owner)  # not come yet


def test_nothing_is_dated_behind_the_last_close(arta, owner):
    ledger.close_day(D1, {}, user=owner)
    ledger.close_day(D3, {}, user=owner)  # D2 had no cash: it needed no close
    for method in (Payment.Method.CASH, Payment.Method.CARD):
        with pytest.raises(ValidationError):
            ledger.post(arta, D("100"), "ALL", date=D2, method=method)
    with pytest.raises(ValidationError):
        ClinicCost.objects.create(date=D2, kind="Taksi", amount=D("500"), currency="ALL", method=CostMethod.CASH)
    ClinicCost.objects.create(date=D2, kind="Ujë", amount=D("500"), currency="ALL", method=CostMethod.TRANSFER)
    assert ledger.post(arta, D("100"), "ALL", date=D1 - timedelta(days=1)).pk  # history before the first close
    assert ledger.post(arta, D("100"), "ALL", date=D3 + timedelta(days=1), confirm_duplicate=True).pk


def test_an_amount_to_pay_at_the_next_visit_is_still_paid_after_its_day_closed(arta, owner):
    expected = Payment.objects.create(person=arta, status=Payment.Status.EXPECTED, amount=D("2000"), currency="ALL",
                                      method="cash", date=D1)
    ledger.close_day(D1, {}, user=owner)
    paid = ledger.settle_expected(expected)
    assert (paid.status, paid.date) == (Payment.Status.PAID, timezone.localdate())
