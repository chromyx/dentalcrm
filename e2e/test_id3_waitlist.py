from django.urls import reverse
from django.utils import timezone
from playwright.sync_api import expect

from apps.clinic import messaging
from apps.clinic.models import WaitOffer
from apps.clinic.tests.test_id3_waitlist import slot  # noqa: F401
from apps.clinic.tests.test_n1_messages import NOW, clean_provider, config, patient  # noqa: F401


def test_enroll_and_accept(owner, live_server, slot):
    p = patient("Demo", phone="+355691111001")
    owner.goto(live_server.url + reverse("clinic:waitlist") + f"?person={p.pk}")
    owner.select_option("#id_doctor", str(slot.visit.doctor_id))
    owner.fill("#id_until", timezone.localdate(slot.starts_at).isoformat())
    owner.check("#id_consent")
    owner.locator('button:has-text("Join waiting list")').click()
    expect(owner.locator("#id_consent")).to_have_count(0)
    messaging.run(NOW)
    owner.reload()
    expect(owner.locator("article")).to_have_count(1)
    assert owner.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
    owner.locator("article input[name=confirmed]").check()
    owner.locator("article button[value=accept]").click()
    expect(owner.locator("article")).to_have_count(0)
    assert WaitOffer.objects.get().booked.visit.person_id == p.pk
