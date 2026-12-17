"""Claude's Q1 review in Chromium (390 and 1280 px), Staff, synthetic data only: two desks finishing the same booked
visit (one of them pressing Save twice), and a paused copy (docs/kartela/KONTROLLI.md Q1-2…Q1-6)."""

from datetime import datetime, time, timedelta

import pytest
from django.urls import reverse
from django.utils import timezone


pytestmark = pytest.mark.django_db(transaction=True)
PASSWORD = "e2e-only-pass-1"


def _login(page, base, username):
    page.goto(base + reverse("accounts:login"))
    page.fill("[name=username]", username)
    page.fill("[name=password]", PASSWORD)
    page.press("[name=password]", "Enter")
    page.wait_for_url(lambda url: "/login" not in url)


@pytest.fixture
def clinic(django_user_model):
    from apps.clinic.models import Doctor
    from apps.people.models import Person
    from apps.people.services import make_patient
    from apps.visits import services

    for name in ("desk1", "desk2"):
        django_user_model.objects.create_user(name, password=PASSWORD)
    doctor = Doctor.objects.create(name="Dr. Sintetike")
    arta = Person.objects.create(first_name="Arta", last_name="Sintetike", phone="+355691119999")
    make_patient(arta)
    when = timezone.make_aware(datetime.combine(timezone.localdate(), time(9)))
    from apps.visits.models import Appointment

    booked = services.book(arta, Appointment(starts_at=when, duration_minutes=30), doctor)
    return arta, booked


def _fill_visit(page, base, person):
    page.goto(base + reverse("clinic:register_for", args=[person.pk]))
    page.locator("label.k-seg-opt:has(input[name=doctor])").first.click()
    page.locator("[name=row_name]").first.fill("Mbushje")
    page.locator("[name=row_price]").first.fill("3000")


def test_two_desks_finish_the_same_booked_visit_once(clinic, live_server, browser, browser_context_args):
    from apps.clinic.models import Receipt
    from apps.visits.models import Visit

    arta, booked = clinic
    desks = []
    for name in ("desk1", "desk2"):
        context = browser.new_context(**browser_context_args)  # a second desk: its own login, same size
        page = context.new_page()
        _login(page, live_server.url, name)
        _fill_visit(page, live_server.url, arta)  # both open the form while the booking is still open
        assert page.locator("select[name=booking]").input_value() != ""  # the booking is chosen for them
        desks.append((context, page))
    first, second = (page for _c, page in desks)
    first.locator("#k-form button.k-save-btn[value=save]:visible").first.dblclick()  # a double press: one save
    first.wait_for_url("**/klinika/receipt/**")
    second.locator("#k-form button.k-save-btn[value=save]:visible").first.click()
    second.wait_for_load_state()
    assert "Check the appointment and select it again." in second.locator("body").inner_text()
    booked.refresh_from_db()
    assert booked.status == Visit.Status.DONE and Visit.objects.filter(person=arta).count() == 1
    assert Receipt.objects.filter(visit__person=arta).count() == 1
    for context, _page in desks:
        context.close()


def test_a_paused_copy_opens_the_chart_and_nothing_else(clinic, live_server, page, size, errors):
    from django.core.files.base import ContentFile

    from apps.core import control
    from apps.people.models import Person

    arta, _booked = clinic
    arta.photo.save("synthetic.jpg", ContentFile(_jpeg()), save=True)
    control.set_paid_until(timezone.localdate() - timedelta(days=90), trial=None)
    _login(page, live_server.url, "desk1")
    assert "/patients/" in page.url  # Klinika, the staff's usual start, is closed: the patient list opens
    page.goto(live_server.url + reverse("people:detail", args=[arta.pk]))
    assert "Kartela is paused" in page.locator("body").inner_text()
    photo = page.locator(f"img[src*='/people/{arta.pk}/photo/']")
    if photo.count():  # shown on the chart when there is one
        assert photo.first.evaluate("img => img.complete && img.naturalWidth > 0")
    page.goto(live_server.url + reverse("people:patient_create"))
    assert "/patients/new/" not in page.url and Person.objects.count() == 1
    assert page.evaluate("document.documentElement.scrollWidth - window.innerWidth") <= 1


def _jpeg():
    from io import BytesIO

    from PIL import Image

    out = BytesIO()
    Image.new("RGB", (16, 16), (120, 90, 90)).save(out, "JPEG")
    return out.getvalue()
