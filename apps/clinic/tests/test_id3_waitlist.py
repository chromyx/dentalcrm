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


@pytest.mark.parametrize("sent", [False, True])
def test_patient_merge_keeps_one_active_entry_and_both_offer_rows(slot, client, django_user_model, sent):
    client.force_login(django_user_model.objects.create_superuser("owner"))
    earlier, later = join(slot, 1), join(slot, 2, minutes=25)
    expired = WaitOffer.objects.create(entry=earlier, source=slot, start=slot.starts_at,
                                      created=NOW - timedelta(hours=1), expires=NOW, outcome="expired")
    now = timezone.now()
    offer = WaitOffer.objects.create(entry=later, source=slot, start=slot.starts_at,
                                    created=now, expires=now + timedelta(minutes=30))
    message = Message.objects.create(key=f"wait:{offer.pk}", person=later.person, kind=Message.Kind.WAIT,
                                     due_at=now, expires_at=offer.expires, status="sent" if sent else "pending")
    response = client.post(reverse("people:merge", args=[earlier.person_id]), {"other": later.person_id})
    assert response.status_code == 302
    winner = later if sent else earlier
    assert list(WaitEntry.objects.filter(person=earlier.person, active=True)) == [winner]
    assert WaitEntry.objects.filter(person=earlier.person).count() == 2
    offer.refresh_from_db()
    expired.refresh_from_db()
    message.refresh_from_db()
    assert offer.outcome == ("" if sent else "withdrawn")
    assert expired.outcome == "expired"
    assert message.person_id == earlier.person_id


def test_patient_merge_with_two_sent_offers_explains_conflict(slot, client, django_user_model):
    client.force_login(django_user_model.objects.create_superuser("owner"))
    entries = [join(slot, n) for n in (1, 2)]
    other_slot = book(patient("Other prior"), slot.starts_at + timedelta(hours=2), slot.visit.doctor)
    other_slot.status = Appointment.Status.CANCELLED
    other_slot.save(update_fields=["status"])
    now = timezone.now()
    for entry, source in zip(entries, (slot, other_slot)):
        offer = WaitOffer.objects.create(entry=entry, source=source, start=source.starts_at,
                                        created=now, expires=now + timedelta(minutes=30))
        Message.objects.create(key=f"wait:{offer.pk}", person=entry.person, kind=Message.Kind.WAIT,
                               due_at=now, expires_at=offer.expires, status="sent")
    response = client.post(reverse("people:merge", args=[entries[0].person_id]), {"other": entries[1].person_id})
    assert response.status_code == 200
    assert b"Resolve one in the waiting list" in response.content
    assert WaitEntry.objects.filter(pk__in=[e.pk for e in entries], active=True).count() == 2
    assert WaitOffer.objects.filter(entry__in=entries, outcome="").count() == 2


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


@pytest.fixture
def offered(slot, config, client, django_user_model):
    """The first patient was sent the offer, then withdrew WhatsApp; another one waits behind them."""
    first, second = join(slot, 1), join(slot, 2)
    messaging.run(NOW)
    offer = WaitOffer.objects.get()
    assert offer.entry == first and Message.objects.get(kind="wait").status == "sent"
    first.person.consent_whatsapp = False
    first.person.save()
    client.force_login(django_user_model.objects.create_user("desk"))
    return offer, second, {"action": "accept", "confirmed": "yes"}, reverse("clinic:wait_decide", args=[offer.pk])


def test_yes_by_phone_after_withdrawing_whatsapp(offered, client):
    offer, second, yes, path = offered
    sent = len(providers.TEST_SENT)
    messaging.run(NOW + timedelta(minutes=5))  # the job neither takes the offer away nor gives the slot to the next one
    assert WaitOffer.objects.get().outcome == ""
    client.post(path, {"action": "accept"})  # the patient's yes is still asked
    assert not Appointment.objects.filter(status="planned").exists()
    client.post(path, yes)
    client.post(path, yes)
    assert Appointment.objects.get(status="planned").visit.person == offer.entry.person
    messaging.run(NOW + timedelta(minutes=10))
    assert len(providers.TEST_SENT) == sent  # nothing more is sent to them, and no one else gets the taken slot
    offer.entry.person.refresh_from_db()
    assert offer.entry.person.consent_whatsapp is False and WaitOffer.objects.count() == 1


def test_a_stopped_number_can_still_say_yes_by_phone(offered, client, config):
    from apps.clinic.models import WhatsAppReply

    offer, _second, yes, path = offered
    person = offer.entry.person
    person.consent_whatsapp = True
    person.save()
    WhatsAppReply.objects.create(provider_id="stop", intent="review", blocked_number=messaging.number_key(person.phone, config))
    messaging.run(NOW + timedelta(minutes=5))
    client.post(path, yes)
    assert Appointment.objects.get(status="planned").visit.person == person


def test_the_phone_yes_keeps_expiry_and_clash_rules(offered, client, slot):
    offer, second, yes, path = offered
    WaitOffer.objects.filter(pk=offer.pk).update(expires=timezone.now() - timedelta(minutes=1))
    client.post(path, yes)
    assert not Appointment.objects.filter(status="planned").exists()
    messaging.run(NOW + timedelta(minutes=31))  # expired: the next patient's turn
    assert WaitOffer.objects.get(outcome="").entry == second
    WaitOffer.objects.filter(outcome="").delete()
    WaitOffer.objects.filter(pk=offer.pk).update(outcome="", expires=slot.starts_at)
    taken = book(patient("Other"), slot.starts_at, slot.visit.doctor)
    client.post(path, yes)
    assert Appointment.objects.get(status="planned") == taken


def test_an_offer_never_sent_goes_to_the_next_patient(slot, config):
    first, second = join(slot, 1), join(slot, 2)
    waitlist.plan(config, NOW)  # planned, not sent
    first.person.consent_whatsapp = False
    first.person.save()
    messaging.run(NOW + timedelta(minutes=5))
    assert WaitOffer.objects.get(entry=first).outcome == "unavailable"
    assert WaitOffer.objects.get(outcome="").entry == second
    assert {m["to"] for m in providers.TEST_SENT} == {second.person.phone}
