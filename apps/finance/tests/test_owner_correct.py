"""Owner only (owner, 2026-12-18): change or remove a saved payment from its page. The row is never edited: a reversal
cancels it (and a change posts the new amount), with the reason and who did it. Synthetic patients and fixed dates."""

from datetime import date
from decimal import Decimal

import pytest
from django.urls import reverse

from apps.core.models import ExchangeRate
from apps.finance import ledger
from apps.finance.models import Payment
from apps.people.models import Person

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def deposit():
    ExchangeRate.objects.create(all_per_eur=D("100"))
    person = Person.objects.create(first_name="Arta", last_name="Sintetike")
    return ledger.post(person, D("1000"), "EUR", method=Payment.Method.TRANSFER, date=date(2026, 3, 10))


def login(client, django_user_model, **role):
    client.force_login(django_user_model.objects.create_user("u", password="x" * 12, **role))
    return client


def received(person):
    return sum(p.signed_amount for p in Payment.objects.filter(person=person))


def test_the_owner_changes_the_amount_and_the_original_stays(client, django_user_model, deposit):
    owner = login(client, django_user_model, is_superuser=True, is_staff=True)
    page = owner.get(reverse("finance:payment_edit", args=[deposit.pk])).content.decode()
    assert "Change or remove" in page and reverse("finance:payment_correct", args=[deposit.pk]) in page
    owner.post(reverse("finance:payment_correct", args=[deposit.pk]),
               {"action": "change", "amount": "800", "method": "cash", "reason": "typed 1000 by mistake"})
    assert received(deposit.person) == D("800")
    deposit.refresh_from_db()
    assert deposit.amount == D("1000")  # never edited
    new = Payment.objects.get(corrects=deposit, kind=Payment.Kind.DEPOSIT)
    assert (new.amount, new.method) == (D("800.00"), "cash") and "typed 1000 by mistake · u" in new.reason
    assert "Change or remove (Owner only)" not in owner.get(reverse("finance:payment_edit", args=[deposit.pk])).content.decode()


def test_the_owner_removes_a_payment(client, django_user_model, deposit):
    owner = login(client, django_user_model, is_superuser=True, is_staff=True)
    owner.post(reverse("finance:payment_correct", args=[deposit.pk]), {"action": "remove", "reason": "wrong patient"})
    assert received(deposit.person) == 0 and ledger.balances(deposit.person).get("EUR", {}).get("credit", 0) == 0
    assert Payment.objects.filter(corrects=deposit, kind=Payment.Kind.REVERSAL).count() == 1


def test_a_reason_is_needed_and_nothing_changes_without_it(client, django_user_model, deposit):
    owner = login(client, django_user_model, is_superuser=True, is_staff=True)
    owner.post(reverse("finance:payment_correct", args=[deposit.pk]), {"action": "remove", "reason": " "})
    assert Payment.objects.count() == 1


@pytest.mark.parametrize("role", [{"is_staff": True}, {}])
def test_admin_and_staff_cannot(client, django_user_model, deposit, role):
    user = login(client, django_user_model, **role)
    assert user.post(reverse("finance:payment_correct", args=[deposit.pk]), {"action": "remove", "reason": "x"}).status_code == 403
    assert "Change or remove" not in user.get(reverse("finance:payment_edit", args=[deposit.pk])).content.decode()
    assert Payment.objects.count() == 1
