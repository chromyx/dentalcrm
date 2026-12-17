"""N1: the owner switches automatic messages on, a patient who agreed gets a confirmation (test provider only, nothing
leaves the CRM), a failed one is tried again from Klinika → Messages; the patient form has the consent boxes. Phone
and computer size, no sideways scroll. Synthetic data."""

from datetime import datetime, time, timedelta

import pytest
from django.urls import reverse
from django.utils import timezone


@pytest.mark.django_db(transaction=True)
def test_messages_switched_on_sent_reviewed_and_retried(owner, live_server):
    from apps.clinic import messaging, providers
    from apps.clinic.models import Message, MessagingSettings
    from apps.people.models import Person
    from apps.people.services import make_patient
    from apps.visits import services
    from apps.visits.models import Appointment

    providers.TEST_SENT.clear()
    owner.goto(live_server.url + reverse("clinic:messaging"))
    owner.get_by_label("automatic messages are on").check()
    owner.get_by_label("WhatsApp", exact=True).check()
    owner.get_by_role("button", name="Save").click()
    owner.wait_for_load_state()
    assert MessagingSettings.get().active and MessagingSettings.get().whatsapp
    assert owner.evaluate("document.documentElement.scrollWidth-window.innerWidth") <= 1

    arta = Person.objects.create(first_name="Arta", last_name="Sintetike", phone="+355691110000")
    make_patient(arta)
    owner.goto(live_server.url + reverse("people:edit", args=[arta.pk]))
    owner.get_by_label("agrees to messages by WhatsApp").check()
    owner.get_by_role("button", name="Save").click()
    owner.wait_for_load_state()
    assert Person.objects.get(pk=arta.pk).consent_whatsapp

    now = timezone.make_aware(datetime.combine(timezone.localdate() + timedelta(days=1), time(10)))
    services.book(arta, Appointment(starts_at=now + timedelta(days=2), duration_minutes=30))
    providers.TEST_SCRIPT[:] = ["failed"]
    messaging.run(now)
    owner.goto(live_server.url + reverse("clinic:messages"))  # opens on "To check" when something failed
    body = owner.locator("body").inner_text()
    assert "Arta" in body and "Failed" in body
    owner.get_by_role("button", name="Try again").click()
    owner.wait_for_load_state()
    assert Message.objects.get(kind="confirm").status == "pending"
    messaging.run(now + timedelta(minutes=5))
    owner.goto(live_server.url + reverse("clinic:messages") + "?show=sent")
    assert "Accepted by the provider" in owner.locator("body").inner_text() and len(providers.TEST_SENT) == 1
    assert owner.evaluate("document.documentElement.scrollWidth-window.innerWidth") <= 1
