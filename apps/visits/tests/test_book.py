"""Calendar → "+": book an appointment from the calendar (owner, 2026-12-11)."""

from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.clinic.models import Doctor
from apps.people.models import Person
from apps.people.services import make_patient
from apps.visits.models import Appointment, Visit

pytestmark = pytest.mark.django_db


def test_staff_book_an_appointment_from_the_calendar(client, django_user_model):
    client.force_login(django_user_model.objects.create_user("reception", password="x" * 12))
    arta = Person.objects.create(first_name="Arta", last_name="Termini")
    make_patient(arta)
    doctor = Doctor.objects.get(name="Gelda Lilo")
    day = timezone.localdate() + timedelta(days=7)
    page = client.get(reverse("visits:book"), {"date": day.isoformat(), "q": "Termini"}).content.decode()
    assert "Arta Termini" in page
    url = reverse("visits:book") + f"?date={day}&person={arta.pk}"
    response = client.post(url, {"doctor": doctor.pk, "starts_at": f"{day}T11:30", "duration_minutes": "30",
                                 "what": "Kontroll"})
    assert response.status_code == 302
    appointment = Appointment.objects.get()
    assert (appointment.what, appointment.visit.doctor, appointment.visit.status, appointment.visit.date) == (
        "Kontroll", doctor, Visit.Status.BOOKED, day)
    week = client.get(reverse("visits:calendar"), {"week": day.isoformat()}).content.decode()
    assert "Arta Termini" in week and "doc-" in week and reverse("visits:book") in week
