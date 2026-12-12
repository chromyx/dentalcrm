"""KT12 speed: the busiest pages ask the database the same number of questions however many patients there are."""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from apps.catalogue.models import Service
from apps.finance.models import Expense, Payment
from apps.people.models import FollowUp, Lead, Person
from apps.people.services import make_patient
from apps.quotations import services as quotes
from apps.visits.models import Appointment, Visit

pytestmark = pytest.mark.django_db


@pytest.fixture
def owner_client(client, django_user_model):
    client.force_login(django_user_model.objects.create_superuser("boss", password="x" * 12))
    return client


def _add(n, tag):
    """n busy patients: paid, a cost, a visit today with an appointment, a follow-up overdue and one due today,
    a sent preventiv waiting for an answer, and n new leads."""
    today, now = timezone.localdate(), timezone.now()
    crown = Service.objects.get(name_en="Zirconia crown")
    for i in range(n):
        person = Person.objects.create(first_name=f"{tag}{i}", last_name="Test", international=True)
        make_patient(person)
        Payment.objects.create(person=person, amount=Decimal("10"), currency="EUR", amount_eur=Decimal("10"),
                               date=today - timedelta(days=40 * (i % 3)))
        Expense.objects.create(person=person, category="other", amount=Decimal("5"), currency="EUR",
                               amount_eur=Decimal("5"), date=today)
        visit = Visit.objects.create(person=person, number=1, status="booked", date=today)
        Appointment.objects.create(visit=visit, starts_at=now + timedelta(hours=1), what="Check")
        FollowUp.objects.create(person=person, kind="call", due_on=today - timedelta(days=1), reason="call back")
        FollowUp.objects.create(person=person, kind="call", due_on=today, reason="today")
        version = quotes.create_quotation(Person.objects.create(first_name=f"Q{tag}{i}", last_name="Test", international=True))
        quotes.add_service_line(version, crown, 1)
        quotes.mark_sent(version)
        lead_person = Person.objects.create(first_name=f"L{tag}{i}", last_name="Test", international=True)
        Lead.objects.create(person=lead_person, received_at=now)


@pytest.mark.parametrize("url", ["finance:overview", "core:home"])
def test_busy_pages_do_not_grow_with_patients(owner_client, django_assert_max_num_queries, url):
    _add(2, "a")
    with CaptureQueriesContext(connection) as few:
        assert owner_client.get(reverse(url)).status_code == 200
    _add(10, "b")
    with django_assert_max_num_queries(len(few) + 2):
        assert owner_client.get(reverse(url)).status_code == 200


def test_finances_chart_counts_each_month_once(owner_client):
    """The 12-month chart, now read in one go, still puts every payment and cost into its own month."""
    from apps.finance import services

    today = timezone.localdate()
    person = Person.objects.create(first_name="Chart", last_name="Test")
    make_patient(person)
    last_month = (today.replace(day=1) - timedelta(days=1)).replace(day=15)
    Payment.objects.create(person=person, amount=Decimal("100"), currency="EUR", amount_eur=Decimal("100"), date=today)
    Payment.objects.create(person=person, amount=Decimal("30"), currency="EUR", amount_eur=Decimal("30"), date=last_month)
    Payment.objects.create(person=person, amount=Decimal("7"), currency="EUR", amount_eur=Decimal("7"),
                           date=today, status=Payment.Status.EXPECTED)  # not received yet: not counted
    Expense.objects.create(person=person, category="other", amount=Decimal("20"), currency="EUR",
                           amount_eur=Decimal("20"), date=last_month)
    chart = services.clinic_overview()["chart"]
    assert len(chart) == 12 and chart[-1]["month"] == today.replace(day=1)
    assert (chart[-1]["received"], chart[-1]["costs"]) == (Decimal("100"), Decimal("0"))
    assert (chart[-2]["received"], chart[-2]["costs"]) == (Decimal("30"), Decimal("20"))
