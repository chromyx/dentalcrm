"""The main paths of a working day, clicked in Chromium at computer and phone size: Klinika's new patient with a
receipt, the patient file's six tabs, and every menu page. Each page must load without JavaScript errors and, on a
phone, without sideways scrolling.

Run: docker compose --profile e2e run --rm e2e
"""

import re

import pytest
from django.urls import reverse

pytestmark = pytest.mark.django_db(transaction=True)

MENU = ["clinic:home", "core:home", "people:lead_board", "people:patient_list", "quotations:list", "finance:overview",
        "visits:calendar", "marketing:campaigns", "core:settings", "core:system_check"]


def fits(page, size):
    if size == "phone":
        width = page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
        assert width <= 1, f"{page.url} scrolls sideways by {width}px on a phone"


def test_every_menu_page_opens(owner, live_server, size):
    for name in MENU:
        response = owner.goto(live_server.url + reverse(name))
        assert response.ok, f"{name}: {response.status}"
        fits(owner, size)


def test_klinika_new_patient_to_receipt_and_patient_file(owner, live_server, size):
    from apps.clinic.models import Doctor

    Doctor.objects.create(name="Dr. Prova")  # browser tests start from an empty database (no seeded doctors)
    owner.goto(live_server.url + reverse("clinic:register"))  # Klinika v2: the patient (name only is enough) ...
    owner.fill("[name=first_name]", "Arta")
    owner.fill("[name=last_name]", "Provë")
    fits(owner, size)
    owner.locator("button[value=visit]").click()
    owner.wait_for_url(re.compile(r"/klinika/new/\d+/"))
    owner.locator("label.k-seg-opt:has(input[name=doctor])").first.click()  # ... the visit ...
    owner.locator("[name=row_name]").first.fill("Mbushje")
    owner.locator("[name=row_price]").first.fill("3000")
    fits(owner, size)
    owner.locator("#k-form button.k-save-btn[value=pay]:visible").first.click()
    owner.wait_for_url(re.compile(r"/klinika/visit/\d+/price/"))  # ... then the total and the payment
    assert owner.input_value("[name=paid]") == "3000"  # paid now follows what is left
    fits(owner, size)
    owner.locator("#p-form button.k-save-btn[value=pay]:visible").first.click()
    owner.locator("button[value=save_payment]").click()  # F1c review: Check, then Save what was checked
    owner.wait_for_url(re.compile(r"/klinika/receipt/\d+/"))
    assert "3,000" in owner.content() or "3.000" in owner.content()
    fits(owner, size)

    owner.locator("a[href*='/people/']").first.click()
    owner.wait_for_url(re.compile(r"/people/\d+/"))
    base = owner.url.split("?")[0]
    for tab in ("overview", "preventivs", "visits", "money", "documents", "details"):
        response = owner.goto(f"{base}?tab={tab}")
        assert response.ok, tab
        fits(owner, size)
        if tab == "visits":
            assert "Mbushje" in owner.content()  # the treatment saved in Klinika is on the patient's visit
