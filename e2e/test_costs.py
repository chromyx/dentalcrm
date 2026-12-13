"""L1 in a real Chromium, at computer and phone size: "+ Cost" from a visit (quick fields, "More" closed, the patient's
bill only when ticked, with its preview), the clinic cost from Finances, and the lab bill matched to an existing job
then confirmed. No sideways scrolling, no JavaScript errors. Synthetic data."""

import re
from datetime import date
from decimal import Decimal

import pytest
from django.urls import reverse

pytestmark = pytest.mark.django_db(transaction=True)


def fits(page):
    assert page.evaluate("document.documentElement.scrollWidth - window.innerWidth") <= 1, page.url


def test_cost_from_a_visit_billed_on_purpose(owner, live_server, size):
    from apps.core.models import ExchangeRate
    from apps.finance.models import Expense
    from apps.people.models import Person
    from apps.visits.models import Visit, VisitItem

    ExchangeRate.objects.create(all_per_eur=Decimal("100"))
    person = Person.objects.create(first_name="Arta", last_name="Prova")
    visit = Visit.objects.create(person=person, status=Visit.Status.DONE, pricing=Visit.Pricing.CONFIRMED,
                                 currency="ALL", date=date(2026, 3, 9))
    VisitItem.objects.create(visit=visit, name="Kurorë", unit_price=Decimal("5000"))
    page = owner
    page.set_default_timeout(5000)
    page.goto(live_server.url + reverse("people:detail", args=[person.pk]) + "?tab=visits")
    page.locator(f"a[href*='?visit={visit.pk}']").first.click()
    page.wait_for_url(re.compile(r"/expenses/new/"))
    assert page.input_value("[name=currency]") == "ALL" and page.input_value("[name=visit]") == str(visit.pk)
    assert not page.locator("[name=supplier]").is_visible()  # under "More"
    assert not page.locator("[name=bill_price]").is_visible()  # no charge unless ticked
    fits(page)
    page.select_option("[name=category]", "food")
    page.fill("[name=amount]", "800")
    page.check("[name=bill_patient]")
    assert page.input_value("[name=bill_price]") == "800"  # starts at the cost, editable
    page.fill("[name=bill_price]", "1000")
    assert "200" in page.locator("#bill-preview").inner_text()
    fits(page)
    page.locator("form.card button[type=submit]").click()
    page.wait_for_url(lambda url: "tab=visits" in url)
    e = Expense.objects.get()
    assert e.billed_item.unit_price == Decimal("1000") and e.billed_item.is_extra


def test_clinic_cost_and_lab_bill(owner, live_server, size, tmp_path):
    from weasyprint import HTML

    from apps.core.models import ExchangeRate
    from apps.finance.models import ClinicCost, Expense, SupplierInvoice
    from apps.people.models import Person

    ExchangeRate.objects.create(all_per_eur=Decimal("100"))
    person = Person.objects.create(first_name="Besa", last_name="Prova")
    job = Expense.objects.create(person=person, category="lab", amount=Decimal("80"), currency="EUR",
                                 date=date(2026, 3, 5), supplier="Lab Prova", reference="J-101",
                                 status=Expense.Status.PLANNED)
    page = owner
    page.set_default_timeout(5000)
    page.goto(live_server.url + reverse("finance:overview"))
    page.locator(f"a[href='{reverse('finance:cost_create')}']").first.click()
    page.fill("[name=kind]", "Ujë")
    page.fill("[name=amount]", "1500")
    page.select_option("[name=currency]", "ALL")
    fits(page)
    page.locator("form.card button[type=submit]").click()
    page.wait_for_url(lambda url: url.rstrip("/").endswith("/costs"))
    assert ClinicCost.objects.get().amount == Decimal("1500")

    pdf = tmp_path / "bill.pdf"
    pdf.write_bytes(HTML(string="<pre>Lab Prova\nFatura nr 2026/14\n05.03.2026 kurore J-101 80,00\n"
                                "09.03.2026 ure J-102 40,00\nTotali 120,00</pre>").write_pdf())
    page.goto(live_server.url + reverse("finance:lab_bill"))
    page.set_input_files("[name=pdf]", str(pdf))
    page.locator("form.card button[type=submit]").first.click()
    page.wait_for_selector("#bill-check")
    page.fill("[name=supplier]", "Lab Prova")
    page.fill("[name=bill_date]", "2026-03-31")
    page.select_option("[name=currency]", "EUR")
    page.click("button[value=match]")
    page.wait_for_selector("#bill-check")
    assert page.locator("[name=choice]").first.input_value() == f"expense:{job.pk}"
    fits(page)
    page.click("button[value=save]")
    page.wait_for_url(lambda url: url.rstrip("/").endswith("/costs"))
    invoice = SupplierInvoice.objects.get()
    assert invoice.expenses.get() == job and invoice.costs.get().amount == Decimal("40")
