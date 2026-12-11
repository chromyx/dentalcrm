"""D3: flights, hotels and transfers are the cost rows with booking details; arrivals on Today and the Calendar."""

from datetime import datetime, time, timedelta
from decimal import Decimal

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.finance.models import Expense
from apps.people.models import Person
from apps.visits.models import Visit

pytestmark = pytest.mark.django_db


@pytest.fixture
def logged_in(client, django_user_model):
    client.force_login(django_user_model.objects.create_user("clinic", password="x" * 12, is_staff=True))
    return client


@pytest.fixture
def person():
    return Person.objects.create(first_name="Giulia", last_name="Bianchi", international=True)


def test_arrival_flight_on_today_and_fills_the_visit(logged_in, person):
    today = timezone.localdate()
    visit = Visit.objects.create(person=person, number=1, status="booked")
    r = logged_in.post(reverse("finance:expense_create", args=[person.pk]), {
        "category": "flight", "amount": "120", "currency": "EUR", "date": today.isoformat(), "status": "paid",
        "paid_by": "clinic", "visit": visit.pk, "direction": "arrival", "starts_at": f"{today}T08:05",
        "ends_at": f"{today}T10:20", "route": "BGY → TIA", "reference": "FR1234"})
    assert r.status_code == 302
    visit.refresh_from_db()
    assert visit.date == today  # the landing day became the visit's first day
    schedule = logged_in.get(reverse("core:home")).content.decode().split('id="schedule"')[1].split("Follow-ups")[0]
    assert "10:20" in schedule and "BGY → TIA" in schedule and "FR1234" in schedule and "arrives today" not in schedule


def test_visit_without_flight_still_shows_as_arriving(logged_in, person):
    Visit.objects.create(person=person, number=1, status="booked", date=timezone.localdate())
    schedule = logged_in.get(reverse("core:home")).content.decode().split('id="schedule"')[1].split("Follow-ups")[0]
    assert "arrives today" in schedule and "Giulia" in schedule


def test_flight_home_and_pickup_on_the_calendar(logged_in, person):
    day = timezone.localdate() + timedelta(days=1)
    at = lambda h: timezone.make_aware(datetime.combine(day, time(h)))  # noqa: E731
    Expense.objects.create(person=person, category="flight", amount=Decimal("90"), direction="departure", starts_at=at(18), route="TIA → BGY")
    Expense.objects.create(person=person, category="transfer", amount=Decimal("20"), starts_at=at(15), route="Hotel → airport")
    html = logged_in.get(reverse("visits:calendar"), {"week": day.isoformat()}).content.decode()
    assert "flies home" in html and "TIA → BGY" in html and "pickup" in html
