"""ID6 in a real browser: hours, a booking outside them, the doctor's code, an absence, dragging. Fictional patients."""

import os
from datetime import timedelta

from django.urls import reverse
from playwright.sync_api import expect

from apps.clinic.models import Absence, Doctor, DoctorRequest
from apps.clinic.tests.test_id6_hours import MONDAY, at, patient
from apps.visits import services
from apps.visits.models import Appointment


def look(page, name, size):
    page.wait_for_load_state("load")  # with its stylesheet
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"), name
    if os.environ.get("SHOTS"):
        page.screenshot(path=f"{os.environ['SHOTS']}/id6-{name}-{size}.png", full_page=True)


def test_hours_request_and_absence(owner, live_server, size):
    doctor = Doctor.objects.create(name="Doktor Orar")
    doctor.set_code("482913")
    doctor.save()
    person = patient("Demo", phone="+355691111001")
    owner.goto(live_server.url + reverse("clinic:hours") + f"?doctor={doctor.pk}")
    for day in range(5):
        for field, value in (("from0", "09:00"), ("to0", "13:00"), ("from1", "15:00"), ("to1", "19:00")):
            owner.fill(f"#id_d{day}_{field}", value)
    look(owner, "hours", size)
    owner.locator("main form button[type=submit], form.card button[type=submit]").last.click()
    expect(owner.locator("#id_d0_from1")).to_have_value("15:00")

    owner.goto(live_server.url + reverse("visits:book") + f"?person={person.pk}&date={MONDAY}")
    owner.select_option("#id_doctor", str(doctor.pk))
    owner.fill("#id_starts_at", f"{MONDAY}T20:00")
    owner.locator('button:has-text("Save the appointment")').click()
    expect(owner.locator("button[name=ask]")).to_be_visible()
    look(owner, "ask", size)
    owner.locator("button[name=ask]").click()
    expect(owner.locator("article")).to_have_count(1)
    look(owner, "requests", size)
    assert not Appointment.objects.exists()
    owner.goto(live_server.url + reverse("visits:calendar") + f"?week={MONDAY}")
    expect(owner.locator(".cal-item.asked")).to_have_count(1)

    owner.goto(live_server.url + reverse("clinic:doctor_requests"))
    owner.fill("input[name=code]", "482913")
    owner.locator("button[value=agree]").click()
    expect(owner.locator("article")).to_have_count(0)
    assert DoctorRequest.objects.get().by_doctor and Appointment.objects.get().starts_at == at(20)

    owner.goto(live_server.url + reverse("clinic:absences"))
    owner.select_option("#id_doctor", str(doctor.pk))
    owner.fill("#id_first", str(MONDAY))
    owner.locator('button:has-text("Add the absence")').click()
    expect(owner.locator("article")).to_contain_text("Demo Sintetike")
    look(owner, "absences", size)
    owner.goto(live_server.url + reverse("visits:calendar") + f"?week={MONDAY}")
    expect(owner.locator(".cal-away")).to_have_count(1)
    look(owner, "week", size)
    owner.goto(live_server.url + reverse("visits:calendar") + f"?day=1&week={MONDAY}")
    look(owner, "day", size)


def test_dragging_onto_a_day_the_doctor_is_away_offers_to_ask(owner, live_server, size, errors):
    if size == "phone":
        return  # dragging is for the computer; phones use the appointment's page
    doctor, tuesday = Doctor.objects.create(name="Doktor Provë"), MONDAY + timedelta(days=1)
    visit = services.book(patient("Demo"), Appointment(starts_at=at(10), duration_minutes=30), doctor)
    Absence.objects.create(doctor=doctor, starts_at=at(0, day=tuesday), ends_at=at(0, day=tuesday + timedelta(days=1)))
    asked = []
    owner.on("dialog", lambda d: (asked.append(d.message), d.accept()))
    owner.goto(live_server.url + reverse("visits:calendar") + f"?week={MONDAY}")
    owner.drag_and_drop("[data-move]", f'.day[data-date="{tuesday}"]')
    expect(owner.locator(f'.day[data-date="{tuesday}"] .cal-item.asked')).to_have_count(1)
    assert len(asked) == 1 and "Ask the doctor?" in asked[0]
    assert visit.appointments.get().starts_at == at(10) and DoctorRequest.objects.get().starts_at == at(10, day=tuesday)
    errors[:] = [e for e in errors if "409" not in e]  # the browser logs the refusal itself
