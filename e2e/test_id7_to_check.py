"""ID7 in a real browser: a cut-off scan and an unclear one are found from Klinika on one list, looked at and linked."""

import os

from django.urls import reverse
from playwright.sync_api import expect

from apps.clinic import scans
from apps.clinic.lab import file_message
from apps.clinic.models import LabMailbox, MailTrouble, ScanIntake
from apps.clinic.tests.test_l2_scans import PDF, scan
from apps.people.models import Person
from apps.people.services import make_patient
from apps.visits.models import Visit


def test_from_klinika_to_the_chart(owner, live_server, size, settings, tmp_path):
    settings.MEDIA_ROOT = str(tmp_path)
    box = LabMailbox.get()
    box.senders, box.scan_prefix, box.trusted_receiver = "scan@lab.example", "AAA", "mx.example.com"
    box.save()
    p = Person.objects.create(first_name="Zelinda", last_name="Sintetik")
    make_patient(p)
    order = scans.new_order(Visit.objects.create(person=p, number=1, status=Visit.Status.BOOKED))
    file_message(scan("", message_id="<a@lab>", subject="Skanim pa kod " + "gjatë" * 12))
    file_message(scan(order.code, message_id="<b@lab>", files=(("gjysma.pdf", PDF[:400]),)))
    MailTrouble.objects.create(identity="<c@lab>", sender="scan@lab.example", subject="E prishur", error="LookupError", tries=7)
    owner.goto(live_server.url + reverse("clinic:home"))
    owner.locator("a.pill", has_text="3 to check").click()
    expect(owner.locator("article")).to_have_count(3)
    owner.wait_for_load_state("load")
    assert owner.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
    if os.environ.get("SHOTS"):
        owner.screenshot(path=f"{os.environ['SHOTS']}/id7-list-{size}.png", full_page=True)
    owner.locator("article", has_text="E prishur").locator("button").click()
    expect(owner.locator("article")).to_have_count(2)
    owner.locator("article", has_text="Skanim pa kod").locator("a.btn").click()
    card = owner.locator(f"#scan-{ScanIntake.objects.get(message_id='<a@lab>').pk}")
    file = owner.context.request.get(live_server.url + card.locator("a.btn", has_text="See file").get_attribute("href"))
    assert file.ok and file.body() == PDF
    card.locator("[name=code]").fill(order.code)
    card.locator("button[value=link]").click()
    owner.wait_for_selector(f"text=Scan filed on {order.code}")
    owner.goto(live_server.url + reverse("clinic:to_check"))
    expect(owner.locator("article")).to_have_count(0)  # the cut-off one closed with it
