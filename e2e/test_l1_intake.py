"""L1 automatic lab bills: a bill that waits shows its reason; Try again saves it once; phone and computer size, no
sideways scroll. Synthetic data, no mail server (the processing entry point is called directly)."""

import pytest
from django.urls import reverse

from apps.finance.models import SupplierInvoice
from apps.finance.tests.test_l1_intake import mail


@pytest.mark.django_db(transaction=True)
def test_a_waiting_bill_is_saved_from_the_list(owner, live_server):
    from apps.clinic.lab import file_message
    from apps.clinic.models import LabMailbox
    from apps.core.models import ClinicSettings

    box = LabMailbox.get()
    box.bill_senders, box.bill_supplier, box.trusted_receiver = "bills@lab.example", "Laboratori Sintetik", "mx.example.com"
    box.save()
    file_message(mail())  # no NIPT set yet: waits ("not addressed to this clinic")
    clinic = ClinicSettings.get()
    clinic.tax_id = "K00000000A"
    clinic.save()
    owner.goto(live_server.url + reverse("finance:bills_received"))
    assert "not addressed to this clinic" in owner.locator("body").inner_text()
    assert owner.evaluate("document.documentElement.scrollWidth-window.innerWidth") <= 1
    owner.get_by_role("button", name="Try again").dblclick()
    owner.wait_for_selector("text=Paid by bank transfer")
    assert SupplierInvoice.objects.count() == 1
