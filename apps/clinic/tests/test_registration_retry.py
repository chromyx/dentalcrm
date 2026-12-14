"""Kartela roadmap checks. Run only via pytest on an isolated synthetic test database."""
from datetime import datetime, time, timedelta
import pytest
from django.urls import reverse
from django.utils import timezone
from apps.clinic import messaging, providers
from apps.clinic.models import Doctor, MessagingSettings, Receipt
from apps.core import control, subscription
from apps.core.models import ClinicSettings
from apps.finance.models import Payment
from apps.people.models import Person
from apps.people.services import make_patient
from apps.visits import services
from apps.visits.models import Appointment, Visit

pytestmark = pytest.mark.django_db


@pytest.fixture
def case(client, django_user_model, settings, monkeypatch):
    from django.db import connection
    assert connection.settings_dict["NAME"].startswith("test_")
    settings.MESSAGES_LIVE = False
    monkeypatch.setattr(providers, "SENDERS", {"test": providers.SENDERS["test"]})
    monkeypatch.setattr(providers, "TEST_SENT", [])
    monkeypatch.setattr(providers, "TEST_SCRIPT", [])
    client.force_login(django_user_model.objects.create_user("desk_synthetic"))
    p = Person.objects.create(first_name="Sample", last_name="Synthetic", phone="+355690000000", consent_whatsapp=True)
    make_patient(p)
    a, b = [Doctor.objects.create(name="Synthetic " + suffix) for suffix in ("A", "B")]
    return p, a, b, timezone.localdate()


def book(p, doctor, day, hour):
    when = timezone.make_aware(datetime.combine(day, time(hour)))
    return services.book(p, Appointment(starts_at=when, duration_minutes=30), doctor)


def form(client, p, doctor, day):
    from html.parser import HTMLParser
    url = reverse("clinic:register_for", args=[p.pk])
    page = client.get(url)
    assert page.status_code == 200
    payload = {}

    class Hidden(HTMLParser):
        active = False

        def handle_endtag(self, tag):
            if tag == "form":
                self.active = False

        def handle_starttag(self, tag, attrs):
            fields = dict(attrs)
            if tag == "form":
                self.active = fields.get("id") == "k-form"
            if self.active and tag == "input" and fields.get("type") == "hidden" and fields.get("name"):
                payload[fields["name"]] = fields.get("value", "")
    Hidden().feed(page.content.decode())
    payload["booking"] = page.context["selected"]
    payload.update(doctor=doctor.pk, date=day.isoformat(), currency="ALL", photo_folder="xray",
                   row_service=[""], row_name=["Synthetic service"], row_teeth=["16"], row_price=["5000"], action="save")
    return url, payload


def test_only_booking_control(case, client):
    p, a, b, day = case
    visit = book(p, b, day, 15)
    url, data = form(client, p, b, day)
    assert client.post(url, data).status_code == 302
    visit.refresh_from_db()
    assert visit.status == Visit.Status.DONE and visit.doctor_id == b.pk
    assert Receipt.objects.filter(visit=visit).count() == 1


def test_changed_submit_and_deliberate_new_visit(case, client):
    p, doctor, _, day = case
    url, data = form(client, p, doctor, day)
    assert client.post(url, data).status_code == 302
    assert client.post(url, dict(data, row_price=["6000"])).status_code == 200
    assert Receipt.objects.count() == 1
    url, fresh = form(client, p, doctor, day)
    assert client.post(url, fresh).status_code == 302
    assert Receipt.objects.count() == 2


@pytest.mark.django_db(transaction=True)
def test_two_simultaneous_submissions_return_one_visit(case, client):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from django.db import connections
    from django.test import Client

    patient, doctor, _, day = case
    url, data = form(client, patient, doctor, day)
    ready = Barrier(2)

    def submit():
        desk = Client()
        desk.cookies.update(client.cookies)
        try:
            ready.wait(timeout=10)
            response = desk.post(url, data)
            return response.status_code, response.get("Location")
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = [pool.submit(submit) for _ in range(2)]
        first, second = [future.result(timeout=30) for future in results]
    assert first == second and first[0] == 302
    assert Visit.objects.filter(person=patient).count() == 1
    assert Receipt.objects.filter(visit__person=patient).count() == 1


def test_moved_slot_keeps_original_draft(case, client):
    p, doctor, _, day = case
    visit = book(p, doctor, day, 9)
    url, data = form(client, p, doctor, day)
    appointment = visit.appointments.get()
    appointment.starts_at += timedelta(hours=1)
    appointment.save()
    assert client.post(url, data).status_code == 200
    assert not Receipt.objects.exists()


def test_pause_limits_clinic_to_chart_reads(case, client):
    from apps.gcal.tasks import sync
    from apps.marketing.tasks import sync_leads
    from apps.people.tasks import refresh_journeys
    from apps.quotations.tasks import expire_preventivs

    p, _, _, day = case
    control.set_paid_until(day - timedelta(days=90), trial=None)
    assert client.get(reverse("people:detail", args=[p.pk])).status_code == 200
    for name in ("people:patient_create", "people:patient_import", "clinic:register"):
        assert client.get(reverse(name)).status_code == 302
        assert client.post(reverse(name), {"first_name": "Blocked"}).status_code == 302
    assert Person.objects.count() == 1
    for task in (sync, sync_leads, refresh_journeys, expire_preventivs):
        assert task() == 0


@pytest.mark.parametrize("language", ["sq", "it"])
def test_decimal_values_for_payment_scripts(case, client, settings, language):
    from decimal import Decimal
    from apps.clinic import services as clinic

    patient, doctor, _, day = case
    visit = clinic.record_visit(patient, date=day, currency="EUR", doctor=doctor, confirm=True,
                                rows=[{"name": "Synthetic", "teeth": [], "unit_price": Decimal("7.50")}])
    client.cookies[settings.LANGUAGE_COOKIE_NAME] = language
    debts = client.get(reverse("clinic:pay_debts", args=[patient.pk]))
    price = client.get(reverse("clinic:price", args=[visit.pk]))
    assert b'data-left="7.50"' in debts.content
    assert b'data-total="7.50"' in price.content


def test_two_slots_never_silently_finish_the_wrong_one(case, client):
    p, a, b, day = case
    first, second = book(p, a, day, 9), book(p, b, day, 15)
    url, data = form(client, p, b, day)
    assert client.post(url, data).status_code == 200
    data["booking"] = client.get(url, {"appointment": second.appointments.get().pk}).context["selected"]
    response = client.post(url, data)
    first.refresh_from_db()
    second.refresh_from_db()
    assert response.status_code == 302
    assert first.status != Visit.Status.DONE and first.doctor_id == a.pk
    assert not Receipt.objects.filter(visit=first).exists()
    assert second.status == Visit.Status.DONE


@pytest.mark.parametrize("bookings", [0, 1, 2])
def test_lost_response_same_form_replayed(case, client, bookings):
    p, a, b, day = case
    if bookings:
        book(p, a, day, 9)
    if bookings == 2:
        book(p, b, day, 15)
    url, data = form(client, p, a, day)
    results = [client.post(url, data).status_code for _ in range(2)]
    counts = (Visit.objects.filter(person=p).count(), Receipt.objects.filter(visit__person=p).count())
    money = Payment.objects.filter(person=p).count()
    done = Visit.objects.filter(person=p, status=Visit.Status.DONE).count()
    assert money == 0
    if bookings == 2 and results[0] in (200, 409, 422):
        assert counts == (2, 0) and done == 0
    else:
        assert results[0] == 302 and counts == (max(1, bookings), 1) and done == 1


@pytest.mark.parametrize("paused", [False, True])
def test_pause_holds_messages(case, paused):
    p, a, b, day = case
    clinic = ClinicSettings.get()
    clinic.phone = "+355 4 000 0000"
    clinic.save()
    config = MessagingSettings.get()
    config.active = config.whatsapp = True
    config.save()
    now = timezone.make_aware(datetime.combine(day + timedelta(days=1), time(10)))
    book(p, a, day + timedelta(days=3), 11)
    if paused:
        control.set_paid_until(day - timedelta(days=90), trial=None)
    assert (subscription.state()[0] == "paused") == paused
    messaging.run(now)
    observed = len(providers.TEST_SENT)
    assert observed == (0 if paused else 1)
