"""The clinic-wide Finances page: periods, key figures, per patient, who owes, export."""

from datetime import date
from decimal import Decimal

import pytest
from django.urls import reverse

from apps.core.models import ExchangeRate
from apps.finance.models import Expense, Payment
from apps.finance.services import clinic_overview, money, period_range
from apps.people.models import Person
from apps.visits.models import Visit, VisitItem

pytestmark = pytest.mark.django_db
D = Decimal


def test_periods():
    today = date(2026, 3, 15)
    assert period_range("month", today) == (date(2026, 3, 1), date(2026, 3, 31))
    assert period_range("last_month", today) == (date(2026, 2, 1), date(2026, 2, 28))
    assert period_range("quarter", date(2026, 11, 2)) == (date(2026, 10, 1), date(2026, 12, 31))
    assert period_range("year", today) == (date(2026, 1, 1), date(2026, 12, 31))
    assert period_range("all", today) == (None, None)
    assert period_range("custom", today, date(2026, 5, 9), date(2026, 5, 1)) == (date(2026, 5, 1), date(2026, 5, 9))


@pytest.fixture
def clinic():
    ExchangeRate.objects.create(all_per_eur=D("100"))
    from apps.people.services import make_patient

    a = Person.objects.create(first_name="Anna", last_name="Rossi")
    b = Person.objects.create(first_name="Bruno", last_name="Verdi")
    make_patient(a)
    make_patient(b)
    visit = Visit.objects.create(person=a, number=1, status="done", date=date(2026, 1, 5))
    VisitItem.objects.create(visit=visit, name="Implant", unit_price=D("1000"))
    Payment.objects.create(person=a, amount=D("400"), method="cash", date=date(2026, 1, 5), visit=visit)
    Payment.objects.create(person=a, amount=D("10000"), currency="ALL", method="card", date=date(2026, 1, 6))  # = €100
    Payment.objects.create(person=b, kind="refund", amount=D("50"), method="transfer", date=date(2026, 1, 8))
    Expense.objects.create(person=a, category="flight", amount=D("120"), date=date(2026, 1, 5))
    Expense.objects.create(person=b, category="hotel", amount=D("300"), date=date(2026, 1, 7))
    Expense.objects.create(person=b, category="hotel", amount=D("99"), date=date(2026, 1, 7), status="cancelled")
    return a, b


def test_patient_money_from_visits(clinic):
    a, _b = clinic
    m = money(a)
    assert (m["price"]["total"], m["paid"], m["balance"], m["due_now"]) == (D("1000.00"), D("500.00"), D("500.00"), D("500.00"))


def test_clinic_figures(clinic):
    data = clinic_overview("custom", date(2026, 1, 1), date(2026, 1, 31))
    assert data["received"] == D("450.00") and data["costs"] == D("420.00") and data["net"] == D("30.00")
    # F1c: each currency apart; Anna's 10 000 lek credit does not pay her euro visit by itself ("Use credit" with a rate)
    assert data["outstanding"] == {"EUR": D("600.00")} and [o["person"].first_name for o in data["owing"]] == ["Anna"]
    assert data["outstanding_approx"] == D("600.00") and data["received_by"] == {"ALL": D("10000"), "EUR": D("350")}
    assert {label: amount for label, amount, _pct in data["by_method"]}["Card"] == D("100.00")
    assert data["chart"][-1]["received"] == D("450.00")


def test_page_and_export(client, django_user_model, clinic):
    client.force_login(django_user_model.objects.create_user("clinic", password="x" * 12, is_staff=True, is_superuser=True))
    html = client.get(reverse("finance:overview"), {"from": "2026-01-01", "to": "2026-01-31"}).content.decode()
    assert "Patients who still owe" in html and "Per patient" not in html
    csv = client.get(reverse("finance:overview"), {"from": "2026-01-01", "to": "2026-01-31", "export": "csv"})
    text = csv.content.decode("utf-8-sig")
    assert csv["Content-Type"].startswith("text/csv") and "Anna Rossi" in text and "-120.00" in text and "-50.00" in text


def test_leads_that_are_not_patients_are_not_listed_per_patient(clinic):
    lead_only = Person.objects.create(first_name="Only", last_name="Lead")
    Expense.objects.create(person=lead_only, category="lead", amount=D("15"), date=date(2026, 1, 9))
    data = clinic_overview("custom", date(2026, 1, 1), date(2026, 1, 31))
    assert lead_only not in [r["person"] for r in data["rows"]]
    assert data["costs"] == D("435.00")  # the clinic's costs still count it


def test_received_opens_its_own_page_with_every_payment(client, django_user_model, clinic):
    client.force_login(django_user_model.objects.create_user("clinic", password="x" * 12, is_staff=True))
    html = client.get(reverse("finance:overview"), {"period": "all"}).content.decode()
    assert reverse("finance:received") + "?period=all" in html and 'id="payments"' not in html
    html = client.get(reverse("finance:received"), {"period": "all"}).content.decode()
    assert "Anna Rossi" in html and "05.01.2026" in html and reverse("finance:payment_edit", args=[Payment.objects.first().pk]) in html
