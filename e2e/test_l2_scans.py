"""L2 scans: order a scan on the visit card, then a scan without a code waits and is linked by its code from Klinika →
Lab scans; phone and computer size, no sideways scroll. Synthetic data, no mail server."""

import pytest
from django.urls import reverse

from apps.clinic.models import ScanIntake, ScanOrder
from apps.documents.models import Document


@pytest.mark.django_db(transaction=True)
def test_order_then_link_a_waiting_scan(owner, live_server):
    from apps.clinic.lab import file_message
    from apps.clinic.models import LabMailbox
    from apps.clinic.tests.test_l2_scans import scan
    from apps.people.models import Person
    from apps.people.services import make_patient
    from apps.visits.models import Visit

    box = LabMailbox.get()
    box.senders, box.scan_prefix, box.trusted_receiver = "scan@lab.example", "AAA", "mx.example.com"
    box.save()
    p = Person.objects.create(first_name="Zelinda", last_name="Sintetik")
    make_patient(p)
    Visit.objects.create(person=p, number=1, status=Visit.Status.BOOKED)
    owner.goto(live_server.url + reverse("people:detail", args=[p.pk]) + "?tab=visits")
    owner.get_by_role("button", name="+ Order a scan").click()
    owner.wait_for_selector("text=Scan order AAA-")
    order = ScanOrder.objects.get()
    file_message(scan(""))  # the lab forgot the code: waits
    owner.goto(live_server.url + reverse("clinic:scans"))
    assert "No order code in the e-mail." in owner.locator("body").inner_text()
    assert owner.evaluate("document.documentElement.scrollWidth-window.innerWidth") <= 1
    owner.fill("[name=code]", order.code)
    owner.get_by_role("button", name="Link to this order").click()
    owner.wait_for_selector(f"text=Scan filed on {order.code}")
    assert ScanIntake.objects.get().status == "filed" and Document.objects.filter(person=p).count() == 1
