"""The clinic-wide Finances page: totals per period and per patient, never mixing currencies."""

from datetime import date
from decimal import Decimal

import pytest
from django.urls import reverse

from apps.finance.models import Expense
from apps.finance.services import clinic_overview, period_range
from apps.people.models import Person

pytestmark = pytest.mark.django_db
D = Decimal


def test_periods():
    today = date(2026, 3, 15)
    assert period_range("month", today) == (date(2026, 3, 1), date(2026, 3, 31))
    assert period_range("last_month", today) == (date(2026, 2, 1), date(2026, 2, 28))
    assert period_range("year", today) == (date(2026, 1, 1), date(2026, 12, 31))
    assert period_range("all", today) == (None, None)


def test_totals_per_patient_and_group(client, django_user_model):
    a = Person.objects.create(first_name="Anna", last_name="Rossi")
    b = Person.objects.create(first_name="Bruno", last_name="Verdi")
    Expense.objects.create(person=a, category="flight", amount=D("120"), date=date(2026, 1, 5))
    Expense.objects.create(person=a, category="lead", amount=D("20"), date=date(2026, 1, 5))
    Expense.objects.create(person=b, category="hotel", amount=D("300"), date=date(2026, 1, 7))
    Expense.objects.create(person=b, category="hotel", amount=D("99"), date=date(2026, 1, 7), status="cancelled")
    Expense.objects.create(person=b, category="transfer", amount=D("2000"), currency="ALL", date=date(2025, 6, 1))
    data = clinic_overview("all")
    assert data["totals"] == {"EUR": D("440.00"), "ALL": D("2000.00")}
    assert [r["person"] for r in data["rows"]] == [b, a]  # biggest first
    client.force_login(django_user_model.objects.create_user("clinic", password="x" * 12))
    html = client.get(reverse("finance:overview"), {"period": "all"}).content.decode()
    assert "Anna Rossi" in html and "Bruno Verdi" in html and reverse("people:detail", args=[a.pk]) + "?tab=money" in html
