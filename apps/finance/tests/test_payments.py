"""Payments (C1): entered on the Money tab, frozen euro value, receipt PDF, paid per visit."""

from datetime import date
from decimal import Decimal

import pytest
from django.urls import reverse

from apps.core.models import ExchangeRate
from apps.finance import pdf
from apps.finance.models import Payment
from apps.people.models import Person
from apps.visits.models import Visit, VisitItem

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def logged_in(client, django_user_model):
    client.force_login(django_user_model.objects.create_user("clinic", password="x" * 12))
    return client


@pytest.fixture
def person():
    return Person.objects.create(first_name="Marta", last_name="Morales", preferred_language="it")


def post(client, person, **data):
    """F1b: the Money tab's payment page: Check, then Save the reviewed check."""
    from .payment_page import check_and_save

    return check_and_save(client, person, {"amount": "300", "currency": "EUR", "method": "card", "visit": "", "note": "",
                                           **data})


def test_add_payment_for_a_visit_and_see_paid_and_balance(logged_in, person):
    visit = Visit.objects.create(person=person, number=1, status="booked", date=date(2026, 11, 8))
    VisitItem.objects.create(visit=visit, name="Implant", unit_price=D("1200"))
    response = post(logged_in, person, visit=visit.pk, note="deposit at arrival")
    assert response.status_code == 302 and response.url.endswith("?tab=money")
    payment = Payment.objects.get()
    assert payment.amount_eur == D("300.00") and payment.visit == visit and payment.applied_amount == D("300")
    money_tab = logged_in.get(reverse("people:detail", args=[person.pk]), {"tab": "money"}).content.decode()
    # K1a recheck: the booked visit is planned, not owed; the deposit is paid ahead on it (not credit)
    assert "Planned, not done yet €1,200.00 · paid ahead €300.00" in money_tab and "€900.00" not in money_tab
    visits_tab = logged_in.get(reverse("people:detail", args=[person.pk]), {"tab": "visits"}).content.decode()
    assert "paid €300.00" in visits_tab
    from apps.visits.services import mark_done

    mark_done(visit)  # once done, the price and what is left to pay
    money_tab = logged_in.get(reverse("people:detail", args=[person.pk]), {"tab": "money"}).content.decode()
    assert "€1,200.00" in money_tab and "€900.00" in money_tab and "paid ahead" not in money_tab


def test_lek_payment_keeps_the_rate_of_its_day(logged_in, person):
    response = post(logged_in, person, amount="10000", currency="ALL")
    assert response.status_code == 200 and not Payment.objects.exists()  # no rate yet: the page asks for it
    ExchangeRate.objects.create(all_per_eur=D("100"))
    post(logged_in, person, amount="10000", currency="ALL")
    payment = Payment.objects.get()
    assert (payment.amount_eur, payment.rate_used) == (D("100.00"), D("100"))
    ExchangeRate.objects.create(all_per_eur=D("50"))
    payment.note = "changed note only"
    payment.save()
    payment.refresh_from_db()
    assert payment.amount_eur == D("100.00")  # unchanged: frozen


def test_refund_counts_negative_and_receipt_pdf(logged_in, person, django_user_model):
    post(logged_in, person, amount="500")
    deposit = Payment.objects.get()
    admin = django_user_model.objects.create_user("admin", password="x" * 12, is_staff=True)
    from apps.accounts import privileges
    from apps.finance import ledger

    privileges.grant(admin, ["refunds"])

    refund = ledger.return_credit(deposit, D("100"), user=admin, method="transfer", note="moving abroad")
    assert refund.signed_eur == D("-100.00")
    html_it = logged_in.get(reverse("finance:payment_receipt", args=[refund.pk]))
    assert html_it["Content-Type"] == "application/pdf" and html_it.content[:4] == b"%PDF"
    assert refund.number in pdf.receipt_filename(refund)


def test_receipts_appear_in_the_payments_folder(person):
    from apps.documents.services import folders

    Payment.objects.create(person=person, amount=D("50"))
    assert {f["key"]: f["count"] for f in folders(person)}["payments"] == 1


def test_to_be_paid_at_the_next_visit_counts_only_once_marked_paid(logged_in, person):
    visit = Visit.objects.create(person=person, number=2, status="projected")
    VisitItem.objects.create(visit=visit, name="Crowns", unit_price=D("1000"))
    post(logged_in, person, later="on", amount="600", visit=visit.pk, note="second half")
    payment = Payment.objects.get()
    from apps.finance.services import money

    m = money(person)
    assert (m["paid"], m["balance"], m["expected_total"]) == (D("0"), D("1000.00"), D("600.00"))
    tab = logged_in.get(reverse("people:detail", args=[person.pk]), {"tab": "money"}).content.decode()
    assert "To be paid at the next visit" in tab and reverse("finance:payment_mark_paid", args=[payment.pk]) in tab
    logged_in.post(reverse("finance:payment_mark_paid", args=[payment.pk]), {"method": "cash"})
    payment.refresh_from_db()
    assert (payment.status, payment.method) == ("paid", "cash") and money(person)["balance"] == D("400.00")
