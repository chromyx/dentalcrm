"""Automatic tags: the CRM sets and removes them by itself, and the lists filter by them."""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.core.models import Tag
from apps.finance.models import Expense
from apps.people import auto_tags, services
from apps.people.models import FollowUp, Lead, Person
from apps.quotations import services as quotes
from apps.visits.models import Visit

pytestmark = pytest.mark.django_db


@pytest.fixture
def logged_in(client, django_user_model):
    client.force_login(django_user_model.objects.create_user("clinic", password="x" * 12, is_staff=True))
    return client


@pytest.fixture
def patient():
    person = Person.objects.create(international=True, first_name="Anna", last_name="Rossi", phone="+393331112233")
    services.make_patient(person)
    return Person.objects.get(pk=person.pk)


def quote(person):
    from apps.catalogue.models import Service

    version = quotes.create_quotation(person)
    quotes.add_service_line(version, Service.objects.first(), 1)
    return version


def keys(person):
    return set(person.tags.exclude(key=None).values_list("key", flat=True))


def test_preventiv_sent_then_accepted(patient):
    version = quote(patient)
    assert keys(patient) == set()
    quotes.mark_sent(version)
    assert keys(patient) == {"quote_sent"}
    quotes.accept(version, timezone.localdate(), None, "")
    assert keys(patient) == {"quote_accepted"}


def test_visit_flight_hotel_video_and_finished(patient):
    today, now = timezone.localdate(), timezone.now()
    visit = Visit.objects.create(person=patient, number=1, status="booked", date=today + timedelta(days=10))
    Expense.objects.create(person=patient, category="flight", amount=Decimal("90"), direction="arrival",
                           starts_at=now + timedelta(days=10), ends_at=now + timedelta(days=10, hours=2))
    Expense.objects.create(person=patient, category="hotel", amount=Decimal("200"), starts_at=now + timedelta(days=10),
                           ends_at=now + timedelta(days=13))
    services.add_follow_up(patient, today + timedelta(days=2), "Video call", kind=FollowUp.Kind.VIDEO)
    assert keys(patient) == {"visit_booked", "flight_booked", "hotel_booked", "video_booked"}

    visit.date = today
    visit.save()
    assert "in_clinic" in keys(patient) and "visit_booked" not in keys(patient)
    visit.status = Visit.Status.DONE
    visit.save()
    assert "treatment_done" in keys(patient) and "in_clinic" not in keys(patient)


def test_time_alone_is_handled_by_the_hourly_task(patient):
    now = timezone.now()
    flight = Expense.objects.create(person=patient, category="flight", amount=Decimal("90"), starts_at=now + timedelta(hours=1),
                                    ends_at=now + timedelta(hours=3))
    assert "flight_booked" in keys(patient)
    Expense.objects.filter(pk=flight.pk).update(starts_at=now - timedelta(hours=5), ends_at=now - timedelta(hours=3))  # landed
    auto_tags.refresh_all()
    assert "flight_booked" not in keys(patient)


def test_manual_tags_are_untouched_and_automatic_ones_cannot_be_removed_by_hand(logged_in, patient):
    patient.tags.add(Tag.get_or_create_by_name("VIP"))
    Visit.objects.create(person=patient, number=1, status="booked", date=timezone.localdate() + timedelta(days=5))
    auto = Tag.objects.get(key="visit_booked")
    logged_in.post(reverse("people:tags", args=[patient.pk]), {"remove": auto.pk})
    logged_in.post(reverse("people:tags", args=[patient.pk]), {"add": "Visit booked"})
    assert set(patient.tags.values_list("name", flat=True)) == {"VIP", "Visit booked"}


def test_lists_filter_by_automatic_tag(logged_in, patient):
    other = Person.objects.create(first_name="Bruno", last_name="Verdi")
    services.make_patient(other)
    lead_person = Person.objects.create(international=True, first_name="Carla", last_name="Neri")
    Lead.objects.create(person=lead_person)
    for p in (patient, lead_person):
        quotes.mark_sent(quote(p))
    tag = Tag.objects.get(key="quote_sent")
    patients = logged_in.get(reverse("people:patient_list"), {"tag": tag.pk}).content.decode()
    assert "Anna" in patients and "Bruno" not in patients
    leads = logged_in.get(reverse("people:lead_list"), {"tag": tag.pk, "status": "all"}).content.decode()
    assert "Carla" in leads
    assert "Set automatically" in patients and "Preventiv sent" in patients
