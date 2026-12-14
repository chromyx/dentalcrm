"""Claude's independent review of Codex's Q1 fixes (docs/kartela/KONTROLLI.md Q1-2…Q1-4). Synthetic data only.
Each test failed before its fix."""
from datetime import timedelta

import pytest
from django.core.files.base import ContentFile
from django.test import Client, override_settings
from django.urls import reverse

from apps.clinic.models import Receipt
from apps.core import control
from apps.visits.models import Appointment, Visit

from .test_k0_findings import gelda  # noqa: F401  (fixture)
from .test_registration_retry import book, case, form  # noqa: F401  (fixture)

pytestmark = pytest.mark.django_db
KEY = "synthetic-control-key-0123456789"


@override_settings(KARTELA_CONTROL_KEY=KEY)
def test_q1_2_a_paused_copy_still_answers_kartela_and_the_hosting_check(case):
    day = case[3]
    control.set_paid_until(day - timedelta(days=90), trial=None)
    status = Client().get(reverse("core:control_status"), HTTP_AUTHORIZATION=f"Bearer {KEY}")
    assert status.status_code == 200 and status.json()  # the operator's Kartela clinics page reads it
    assert Client().get(reverse("core:health")).status_code == 200  # Coolify's check, not a redirect


def test_q1_3_a_paused_chart_still_shows_the_patients_photo(case, client):
    p, _, _, day = case
    p.photo.save("synthetic.jpg", ContentFile(b"\xff\xd8\xff synthetic"), save=True)
    control.set_paid_until(day - timedelta(days=90), trial=None)
    assert client.get(reverse("people:detail", args=[p.pk])).status_code == 200
    assert client.get(reverse("people:photo", args=[p.pk])).status_code == 200


def test_q1_4_yesterdays_booking_registered_today_is_completed_not_doubled(case, client):
    p, doctor, _, today = case
    yesterday = today - timedelta(days=1)
    booked = book(p, doctor, yesterday, 10)
    url, data = form(client, p, doctor, yesterday)  # the desk opens Klinika today and sets yesterday's date
    response = client.post(url, data)
    if response.status_code == 200:  # asked to choose: yesterday's appointment must be offered
        options = [value for value, _label in response.context["choices"]]
        assert len(options) == 1
        response = client.post(url, dict(data, booking=options[0]))
    assert response.status_code == 302
    booked.refresh_from_db()
    assert Visit.objects.filter(person=p).count() == 1 and booked.status == Visit.Status.DONE
    assert booked.appointments.get().status == Appointment.Status.DONE
    assert Receipt.objects.filter(visit=booked).count() == 1


def test_q1_6_the_same_page_sent_again_with_other_amounts_is_refused_not_reported_as_saved(gelda):
    from decimal import Decimal as D

    from django.core.exceptions import ValidationError

    from apps.clinic import services as clinic
    from apps.finance import ledger
    from apps.finance.models import Payment

    from .test_k0_findings import _two_debts, waiting_visit

    a, b = _two_debts(gelda)
    clinic.pay_visits(a.person, {a: D("7000"), b: D("2000")}, request_key="q16-split")
    assert len(clinic.pay_visits(a.person, {a: D("7000"), b: D("2000")}, request_key="q16-split")) == 2  # a retry
    with pytest.raises(ValidationError):  # the back button, another amount typed, the old key
        clinic.pay_visits(a.person, {b: D("3000")}, request_key="q16-split")
    ledger.post(a.person, D("500"), "ALL", request_key="q16-one")
    with pytest.raises(ValidationError):
        ledger.post(a.person, D("800"), "ALL", request_key="q16-one")
    c = waiting_visit(gelda, days_ago=1)
    clinic.price_and_pay(c, prices={c.items.get().pk: D("4000")}, paid=D("1000"), request_key="q16-price")
    with pytest.raises(ValidationError):
        clinic.price_and_pay(c, prices={c.items.get().pk: D("4000")}, paid=D("4000"), request_key="q16-price")
    assert Payment.objects.count() == 4


def test_q1_7_after_a_pause_nothing_stale_goes_out_and_nothing_twice(case):
    from datetime import datetime, time

    from django.utils import timezone

    from apps.clinic import messaging, providers
    from apps.clinic.models import Message, MessagingSettings
    from apps.core.models import ClinicSettings

    p, a, _, day = case
    clinic = ClinicSettings.get()
    clinic.phone = "+355 4 000 0000"
    clinic.save()
    config = MessagingSettings.get()
    config.active = config.whatsapp = True
    config.save()
    over = book(p, a, day + timedelta(days=3), 11).appointments.get()
    ahead = book(p, a, day + timedelta(days=9), 11).appointments.get()
    control.set_paid_until(day - timedelta(days=90), trial=None)
    at = lambda days: timezone.make_aware(datetime.combine(day + timedelta(days=days), time(10)))  # noqa: E731
    messaging.run(at(1))
    assert providers.TEST_SENT == []  # paused: held
    for _press in range(2):  # renewed, and the operator presses twice
        control.set_paid_until(day + timedelta(days=30), trial=None)
    messaging.run(at(5))  # the first appointment is over: nothing for it; the one ahead gets its confirmation
    messaging.run(at(5))
    first = list(providers.TEST_SENT)
    messaging.run(at(8) + timedelta(hours=3))  # the day before the second one, after 11:00: its reminder once
    messaging.run(at(8) + timedelta(hours=3))
    sent = providers.TEST_SENT
    assert [m["key"].split(":")[1:4:2] for m in first] == [[f"a{ahead.pk}", "confirm"]]
    assert [m["key"].split(":")[1:4:2] for m in sent] == [[f"a{ahead.pk}", "confirm"], [f"a{ahead.pk}", "r24"]]  # the 24-hour reminder
    assert not any(f":a{over.pk}:" in m["key"] for m in sent)
    assert Message.objects.filter(status=Message.Status.SENT).count() == 2
