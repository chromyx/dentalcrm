"""Calendar → "+": book an appointment from the calendar (owner, 2026-12-11)."""

import re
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


def test_drag_moves_an_appointment_and_the_day_view_has_a_column_per_doctor(client, django_user_model):
    from datetime import datetime

    client.force_login(django_user_model.objects.create_user("reception", password="x" * 12))
    arta = Person.objects.create(first_name="Arta", last_name="Zhvendosja")
    make_patient(arta)
    gelda = Doctor.objects.get(name="Gelda Lilo")
    day = timezone.localdate() + timedelta(days=7)
    visit = Visit.objects.create(person=arta, number=1, status=Visit.Status.BOOKED, date=day, doctor=gelda)
    appt = Appointment.objects.create(visit=visit, starts_at=timezone.make_aware(datetime.combine(day, datetime.min.time()).replace(hour=11, minute=30)), what="Kontroll")
    week = client.get(reverse("visits:calendar"), {"week": day.isoformat()}).content.decode()
    assert reverse("visits:appointment_move", args=[appt.pk]) in week

    later = day + timedelta(days=2)
    client.handler.enforce_csrf_checks = True  # as in a real browser: the script must send the page's token
    token = re.search(r'data-csrf="([^"]+)"', week).group(1)
    url = reverse("visits:appointment_move", args=[appt.pk])
    assert client.post(url, {"date": later.isoformat()}).status_code == 403
    assert client.post(url, {"date": later.isoformat()}, headers={"X-CSRFToken": token}).status_code == 204
    assert client.post(reverse("core:alive"), {"spot": ""}, headers={"X-CSRFToken": token}).status_code == 200  # keep-alive
    client.handler.enforce_csrf_checks = False
    appt.refresh_from_db()
    moved = timezone.localtime(appt.starts_at)
    assert (moved.date(), moved.hour, moved.minute) == (later, 11, 30)
    assert client.post(reverse("visits:appointment_move", args=[appt.pk]), {"date": "x"}).status_code == 400

    page = client.get(reverse("visits:calendar"), {"day": "1", "week": later.isoformat()}).content.decode()
    assert "Gelda Lilo" in page and "Arta Zhvendosja" in page and "window.print()" in page


def test_calendar_says_whose_patient_it_is(client, django_user_model):
    """Owner, 2026-12-12: Eda's patient booked with Gelda shows "patient of Eda Jemin" under the appointment."""
    from datetime import datetime

    client.force_login(django_user_model.objects.create_user("reception", password="x" * 12))
    arta = Person.objects.create(first_name="Arta", last_name="Kujt")
    make_patient(arta)
    eda, gelda = Doctor.objects.get(name="Eda Jemin"), Doctor.objects.get(name="Gelda Lilo")
    day = timezone.localdate() + timedelta(days=7)
    Visit.objects.create(person=arta, number=1, status=Visit.Status.DONE, date=day - timedelta(days=30), doctor=eda)
    visit = Visit.objects.create(person=arta, number=2, status=Visit.Status.BOOKED, date=day, doctor=gelda)
    Appointment.objects.create(visit=visit, starts_at=timezone.make_aware(datetime.combine(day, datetime.min.time()).replace(hour=9)))
    week = client.get(reverse("visits:calendar"), {"week": day.isoformat()}).content.decode()
    assert "patient of Eda Jemin" in week and 'class="cal-key"' in week
    day_view = client.get(reverse("visits:calendar"), {"day": "1", "week": day.isoformat()}).content.decode()
    assert "patient of Eda Jemin" in day_view


def test_booking_from_the_chart_goes_back_to_the_chart_and_nowhere_else(client, django_user_model):
    client.force_login(django_user_model.objects.create_user("reception", password="x" * 12))
    arta = Person.objects.create(first_name="Arta", last_name="Kthimi")
    make_patient(arta)
    chart = reverse("people:detail", args=[arta.pk]) + "?tab=visits"
    link = re.search(r'href="([^"]*appointments/book/[^"]*)"', client.get(chart).content.decode()).group(1).replace("&amp;", "&")
    day, doctor = timezone.localdate() + timedelta(days=7), Doctor.objects.get(name="Gelda Lilo")
    data = {"doctor": doctor.pk, "starts_at": f"{day}T11:30", "duration_minutes": "30", "what": ""}
    assert client.post(link, data).url == chart
    away = client.post(reverse("visits:book") + f"?person={arta.pk}&next=https://evil.example/", {**data, "starts_at": f"{day}T15:30"})
    assert away.url.startswith(reverse("visits:calendar"))
