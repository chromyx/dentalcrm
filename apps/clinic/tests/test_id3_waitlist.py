from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier

import pytest
from django.db import connections
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from apps.clinic import messaging, providers, waitlist
from apps.clinic.models import Doctor, Message, WaitEntry, WaitOffer
from apps.visits.models import Appointment
from .test_n1_messages import book, clean_provider, config, patient, NOW  # noqa: F401

pytestmark = pytest.mark.django_db


@pytest.fixture
def slot(config):
    doctor = Doctor.objects.create(name="Doctor Test")
    a = book(patient("Prior"), NOW + timedelta(days=1), doctor)
    a.status = "cancelled"
    a.save()
    return a


def join(slot, index, **kwargs):
    p = patient("Waiting" + str(index), phone="+35569111000" + str(index))
    return WaitEntry.objects.create(person=p, doctor=slot.visit.doctor, minutes=kwargs.get("minutes", 30),
                                    until=timezone.localdate(slot.starts_at))


def test_order_consent_timeout_and_booking(slot, config, client, django_user_model):
    join(slot, 1, minutes=45)
    no = join(slot, 2)
    no.person.consent_whatsapp = False
    no.person.save()
    first, second = join(slot, 3), join(slot, 4)
    messaging.run(NOW)
    messaging.run(NOW)
    offer = WaitOffer.objects.get()
    assert offer.entry == first
    assert Message.objects.filter(kind="wait", status="sent", person=first.person).count() == 1
    messaging.run(NOW + timedelta(minutes=31))
    offer.refresh_from_db()
    assert offer.outcome == "expired"
    next_offer = WaitOffer.objects.get(outcome="")
    assert next_offer.entry == second
    client.force_login(django_user_model.objects.create_user("desk"))
    assert client.get(reverse("clinic:waitlist")).status_code == 200
    path = reverse("clinic:wait_decide", args=[next_offer.pk])
    client.post(path, {"action": "accept"})
    assert not Appointment.objects.filter(status="planned").exists()
    client.post(path, {"action": "accept", "confirmed": "yes"})
    booked = Appointment.objects.get(status="planned")
    assert booked.visit.person == second.person and booked.starts_at == slot.starts_at
    assert booked.notes == "" and booked.what == ""
    assert client.get(reverse("clinic:waitlist")).context["recovered"] == 0
    booked.status = "done"
    booked.save()
    booked.visit.status = "done"
    booked.visit.save()
    assert client.get(reverse("clinic:waitlist")).context["recovered"] == 30


def test_lost_slot_and_access(slot, config, client, django_user_model):
    e = join(slot, 1)
    waitlist.plan(config, NOW)
    o = WaitOffer.objects.get()
    client.force_login(django_user_model.objects.create_user("desk"))
    path = reverse("clinic:wait_decide", args=[o.pk])
    e.person.owner_only = True
    e.person.save()
    assert client.post(path, {"action":"accept","confirmed":"yes"}).status_code == 404
    e.person.owner_only = False
    e.person.save()
    book(patient("Other"), slot.starts_at, slot.visit.doctor)
    client.post(path, {"action":"accept","confirmed":"yes"})
    assert Appointment.objects.filter(status="planned").count() == 1
    waitlist.plan(config, NOW)
    assert not WaitOffer.objects.filter(outcome="").exists()


def test_signup_and_decline(slot, config, client, django_user_model):
    p = patient("Waiting")
    client.force_login(django_user_model.objects.create_user("desk"))
    url = reverse("clinic:waitlist") + f"?person={p.pk}"
    data = dict(doctor=slot.visit.doctor_id, minutes=25, until=timezone.localdate(slot.starts_at))
    client.post(url, data)
    assert not WaitEntry.objects.exists()
    client.post(url, dict(data, consent="on"))
    other = join(slot, 4)
    waitlist.plan(config, NOW)
    offer = WaitOffer.objects.get()
    client.post(reverse("clinic:wait_decide", args=[offer.pk]), {"action":"decline"})
    waitlist.plan(config, NOW)
    assert WaitOffer.objects.get(outcome="").entry == other


@pytest.mark.django_db(transaction=True)
def test_two_desks_one_winner(slot, config, django_user_model):
    join(slot, 1)
    waitlist.plan(config, NOW)
    o = WaitOffer.objects.get()
    path = reverse("clinic:wait_decide", args=[o.pk])
    desks = [Client(), Client()]
    for i, desk in enumerate(desks):
        desk.force_login(django_user_model.objects.create_user(f"desk{i}"))
    barrier = Barrier(2)

    def accept(client):
        try:
            barrier.wait(timeout=10)
            return client.post(path, {"action":"accept","confirmed":"yes"}).status_code
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert list(pool.map(accept, desks)) == [302, 302]
    assert Appointment.objects.filter(status="planned").count() == 1
    assert WaitOffer.objects.get().outcome == "accepted"
