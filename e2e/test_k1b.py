"""K1b: the calendar refuses a second booking of the same doctor at the same time and says why; the Duplicates page
opens; phone and computer size, no sideways scroll. Synthetic data."""

import pytest
from django.urls import reverse

from apps.visits.models import Appointment


@pytest.mark.django_db(transaction=True)
def test_double_booking_is_refused_and_duplicates_open(owner, live_server):
    from apps.clinic.models import Doctor
    from apps.people.models import Person
    from apps.people.services import make_patient

    doctor = Doctor.objects.create(name="Gelda Sintetike")
    people = []
    for first in ("Arta", "Besa"):
        p = Person.objects.create(first_name=first, last_name="Sintetike", phone="+355691234567")
        make_patient(p)
        people.append(p)
    for p in people:
        owner.goto(live_server.url + reverse("visits:book") + f"?date=2026-03-10&person={p.pk}")
        owner.select_option("[name=doctor]", str(doctor.pk))
        owner.fill("[name=starts_at]", "2026-03-10T10:00")
        owner.get_by_role("button", name="Save the appointment").click()
        owner.wait_for_load_state()
    assert Appointment.objects.count() == 1
    assert "overlaps another planned appointment" in owner.locator("body").inner_text()
    assert owner.evaluate("document.documentElement.scrollWidth-window.innerWidth") <= 1
    owner.goto(live_server.url + reverse("people:duplicates"))
    assert "Compare and merge" in owner.locator("body").inner_text()
    assert owner.evaluate("document.documentElement.scrollWidth-window.innerWidth") <= 1
