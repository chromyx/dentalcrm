"""B1 journey moving by itself, D1 appointments inside visits, the Calendar and Today's schedule."""

from datetime import date, datetime, time, timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.people.models import FollowUp, PatientProfile, Person
from apps.people.services import make_patient, refresh_journey
from apps.visits.models import Appointment, Visit
from apps.visits.services import appointment_saved, calendar_week

pytestmark = pytest.mark.django_db


@pytest.fixture
def logged_in(client, django_user_model):
    client.force_login(django_user_model.objects.create_user("clinic", password="x" * 12, is_staff=True))
    return client


@pytest.fixture
def patient():
    person = Person.objects.create(first_name="Giulia", last_name="Bianchi", international=True)
    make_patient(person)
    return person


def stage(person):
    return PatientProfile.objects.get(person=person).journey_stage


def at(day, hour, minute=0):
    return timezone.make_aware(datetime.combine(day, time(hour, minute)))


class TestJourney:
    def test_moves_forward_with_the_visits(self, patient):
        today = timezone.localdate()
        v1 = Visit.objects.create(person=patient, number=1, status="booked", date=today + timedelta(days=10))
        assert stage(patient) == "visit_planned"
        v1.date = today
        v1.save()
        assert stage(patient) == "arrived"
        v2 = Visit.objects.create(person=patient, number=2, status="projected")
        v1.status = "done"
        v1.save()
        assert stage(patient) == "second_visit"
        v2.status, v2.date = "done", today
        v2.save()
        assert stage(patient) == "completed"
        Visit.objects.create(person=patient, number=3, status="booked", date=today + timedelta(days=200))
        assert stage(patient) == "returning"

    def test_a_stage_set_by_hand_is_not_moved_back(self, patient, logged_in):
        logged_in.post(reverse("people:journey_stage", args=[patient.pk]), {"journey": "travel_booked"})
        assert stage(patient) == "travel_booked"
        Visit.objects.create(person=patient, number=1, status="booked", date=timezone.localdate() + timedelta(days=9))
        assert stage(patient) == "travel_booked"  # "visit planned" would be a step back

    def test_leads_are_not_touched(self):
        lead_person = Person.objects.create(first_name="Lead")
        Visit.objects.create(person=lead_person, number=1, status="booked", date=timezone.localdate())
        assert refresh_journey(lead_person) is None

    def test_no_follow_ups_are_created(self, patient):
        visit = Visit.objects.create(person=patient, number=1, status="booked", date=timezone.localdate())
        visit.status = "done"
        visit.save()
        assert not FollowUp.objects.exists()


class TestAppointments:
    def test_adding_appointments_books_the_visit_and_sets_its_dates(self, logged_in, patient):
        visit = Visit.objects.create(person=patient, number=1)
        day = timezone.localdate() + timedelta(days=5)
        url = reverse("visits:appointment_new", args=[visit.pk])
        logged_in.post(url, {"starts_at": f"{day}T10:00", "duration_minutes": 90, "what": "Implants", "status": "planned"})
        logged_in.post(url, {"starts_at": f"{day + timedelta(days=3)}T15:00", "duration_minutes": 30, "what": "Check",
                             "status": "planned"})
        visit.refresh_from_db()
        assert (visit.status, visit.date, visit.end_date) == ("booked", day, day + timedelta(days=3))
        assert stage(patient) == "visit_planned"
        page = logged_in.get(reverse("visits:edit", args=[visit.pk])).content.decode()
        assert "Implants" in page and "Check" in page

    def test_done_and_no_show_in_one_tap(self, logged_in, patient):
        visit = Visit.objects.create(person=patient, number=1, status="booked", date=timezone.localdate())
        a = Appointment.objects.create(visit=visit, starts_at=at(timezone.localdate(), 9))
        logged_in.post(reverse("visits:appointment_status", args=[a.pk]), {"status": "no_show"})
        a.refresh_from_db()
        assert a.status == "no_show" and not FollowUp.objects.exists()


class TestCalendar:
    def test_week_shows_visit_days_appointments_and_calls_by_time(self, logged_in, patient):
        monday = date(2026, 11, 9)
        visit = Visit.objects.create(person=patient, number=1, status="booked", date=monday, end_date=monday + timedelta(days=2))
        Appointment.objects.create(visit=visit, starts_at=at(monday, 15), what="Crowns")
        Appointment.objects.create(visit=visit, starts_at=at(monday, 9), what="Implants")
        Appointment.objects.create(visit=visit, starts_at=at(monday, 11), what="Cancelled one", status="cancelled")
        FollowUp.objects.create(person=patient, kind="video", due_on=monday, time=time(12), reason="sister's questions")
        days = calendar_week(monday)
        assert [len(d["visits"]) for d in days] == [1, 1, 1, 0, 0, 0, 0]
        assert [i["time"] for i in days[0]["items"]] == [None, time(9), time(12), time(15)]  # arrival first
        assert days[0]["items"][0]["kind"] == "arrives"
        html = logged_in.get(reverse("visits:calendar"), {"week": "2026-11-11"}).content.decode()
        assert "Implants" in html and "sister" in html and "Cancelled one" not in html and "09.11" in html

    def test_todays_schedule_includes_appointments(self, logged_in, patient):
        today = timezone.localdate()
        visit = Visit.objects.create(person=patient, number=1, status="booked", date=today)
        Appointment.objects.create(visit=visit, starts_at=at(today, 10, 30), what="Implants")
        appointment_saved(visit.appointments.first())
        html = logged_in.get(reverse("core:home")).content.decode()
        schedule = html.split('id="schedule"')[1].split("Follow-ups")[0]
        assert "10:30" in schedule and "Implants" in schedule


def test_patient_summary_line_on_every_tab(logged_in, patient):
    from decimal import Decimal

    from apps.visits.models import VisitItem

    visit = Visit.objects.create(person=patient, number=1, status="booked", date=date(2026, 12, 3))
    VisitItem.objects.create(visit=visit, name="Implant", unit_price=Decimal("500"))
    done = Visit.objects.create(person=patient, number=2, status="done", date=date(2026, 11, 3))
    VisitItem.objects.create(visit=done, name="Crown", unit_price=Decimal("900"))
    for tab in ("overview", "documents", "details"):
        html = logged_in.get(reverse("people:detail", args=[patient.pk]), {"tab": tab}).content.decode()
        line = html.split('class="hero-facts"')[1].split('class="hero-follow"')[0]
        # the next visit, and what is owed: only the finished €900, the booked €500 is not owed yet (K1a recheck)
        assert "Visit 1 · 03.12" in line and "€900.00" in line and "€1,400.00" not in line, tab


def test_today_glance_tiles(logged_in, patient):
    html = logged_in.get(reverse("core:home")).content.decode()
    assert 'class="glance"' in html and 'href="#newleads"' in html
