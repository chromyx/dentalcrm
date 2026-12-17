"""L1 review (Codex, 13 Dec 2026, L1_Codex_review.md): the nine failures, as regressions. A cost on a confirmed bill
keeps what was reconciled; a billed cost stays with its visit and its line; Finances counts only what the clinic paid;
a bill is matched and confirmed only against the right supplier and job; an empty or changed bill is never confirmed;
a page's key is bound to its patient and visit. Synthetic data, fixed dates."""

from datetime import date
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.urls import reverse

from apps.clinic.services import price_and_pay
from apps.finance import lab_bill, services
from apps.finance.models import ClinicCost, Expense, SupplierInvoice
from apps.finance.tests.test_l1 import MON, arta, cost, url, visit  # noqa: F401 (fixtures)
from apps.finance.tests.test_l1b import admin, head, job, rows  # noqa: F401 (fixtures)
from apps.people.models import Person

pytestmark = pytest.mark.django_db
D = Decimal


# ---------- 1. invoice integrity ----------

def _confirmed(job):
    invoice, _ = lab_bill.confirm(head(), rows(f"expense:{job.pk}"), "")
    return invoice, ClinicCost.objects.get(invoice=invoice)


def test_a_cost_on_a_bill_keeps_its_amount_on_the_edit_page(admin, job):
    invoice, row = _confirmed(job)
    page = admin.post(reverse("finance:cost_edit", args=[row.pk]), {
        "kind": row.kind, "description": row.description, "amount": "140", "date": row.date.isoformat(),
        "currency": row.currency, "status": "planned", "supplier": row.supplier, "reference": row.reference,
        "method": ""})
    assert page.status_code == 200
    row.refresh_from_db()
    assert row.amount + job.amount == invoice.total == D("120")


@pytest.mark.parametrize("change", [{"amount": D("90")}, {"currency": "ALL"}, {"supplier": "Tjetër"},
                                    {"reference": "J-999"}, {"category": "xray"}, {"paid_by": "patient"},
                                    {"status": "cancelled"}])
def test_an_expense_on_a_bill_is_not_changed_cancelled_or_moved_to_the_patient(job, change):
    _confirmed(job)
    job.refresh_from_db()
    for field, value in change.items():
        setattr(job, field, value)
    with pytest.raises(ValidationError):
        job.save()


def test_a_cost_on_a_bill_is_not_archived_but_is_paid_as_usual(job):
    _, row = _confirmed(job)
    with pytest.raises(ValidationError):
        row.archive()
    row = ClinicCost.objects.get(pk=row.pk)
    row.status, row.method = "paid", "transfer"
    row.save()  # paying it is ordinary
    assert (row.paid_on, row.invoice_id) == (date.today(), row.invoice.pk)


def test_a_page_opened_before_the_bill_never_unlinks_it(job):
    stale = Expense.objects.get(pk=job.pk)
    invoice, _ = _confirmed(job)
    stale.notes = "shënim"
    stale.save()
    assert Expense.objects.get(pk=job.pk).invoice_id == invoice.pk


# ---------- 2. cost ownership ----------

def test_a_billed_cost_stays_with_its_visit(admin, arta):
    v, w = visit(arta), visit(arta)
    assert admin.post(url(v), cost(v, bill_patient="on", bill_price="1000")).status_code == 302
    e = Expense.objects.get()
    assert admin.post(reverse("finance:expense_edit", args=[e.pk]), cost(w)).status_code == 200
    e.refresh_from_db()
    assert e.visit_id == e.billed_item.visit_id == v.pk


def test_repricing_keeps_the_billed_line_and_its_link(admin, arta):
    v = visit(arta)
    admin.post(url(v), cost(v, bill_patient="on", bill_price="1000", description="Drekë"))
    e = Expense.objects.get()
    line = e.billed_item_id
    price_and_pay(v, prices={v.items.get(is_extra=False).pk: D(5000)},
                  extras=[{"name": "Drekë", "unit_price": D(1200)}, {"name": "Taksi", "unit_price": D(500)}])
    e.refresh_from_db()
    assert e.billed_item_id == line and e.billed_item.unit_price == D(1200)
    assert v.items.filter(is_extra=True).count() == 2


def test_repricing_cannot_drop_the_billed_line(admin, arta):
    v = visit(arta)
    admin.post(url(v), cost(v, bill_patient="on", bill_price="1000", description="Drekë"))
    with pytest.raises(ValidationError):
        price_and_pay(v, extras=[])
    assert Expense.objects.get().billed_item is not None
    with pytest.raises(ValidationError):
        Expense.objects.get().billed_item.delete()  # the visit page's "delete row" too


# ---------- 3. clinic totals ----------

def test_a_supplier_paid_by_the_patient_is_no_clinic_cost(arta):
    e = Expense.objects.create(person=arta, category="hotel", amount=D("99"), currency="EUR",
                               paid_by=Expense.PaidBy.PATIENT)
    overview = services.clinic_overview("custom", start=e.date, end=e.date)
    assert overview["costs"] == 0 and overview["cost_groups"] == [] and overview["chart"][-1]["costs"] == 0
    assert services.cost_report(e.date, e.date)["totals"] == {}
    line = [r for r in services.export_csv(e.date, e.date).splitlines() if "99.00" in r][0]
    assert line.endswith(";0.00;0.00")  # still listed, never counted


# ---------- 4. supplier and job ----------

def test_another_job_with_the_same_amount_is_not_suggested(job):
    _, suggested, warning = lab_bill.candidates({**rows()[0], "reference": "J-555"}, job.supplier, "EUR")
    assert suggested == "" and warning


def test_the_supplier_and_job_are_checked_again_at_confirmation(job):
    job.supplier = "Laboratori Tjetër"
    job.save()
    with pytest.raises(ValidationError):
        lab_bill.confirm(head(), rows(f"expense:{job.pk}"), "")
    job.supplier = "Laboratori Sintetik"
    job.save()
    with pytest.raises(ValidationError):
        lab_bill.confirm(head(), [{**rows()[0], "reference": "J-555", "choice": f"expense:{job.pk}"}, rows()[1]], "")
    assert not SupplierInvoice.objects.exists()


# ---------- 5. empty and conflicting bills ----------

def test_a_bill_with_every_line_left_out_is_not_confirmed(job):
    with pytest.raises(ValidationError):
        lab_bill.confirm(head(accept=True), rows("skip", "skip"), "")
    assert not SupplierInvoice.objects.exists()


def test_the_same_number_with_other_lines_is_a_conflict_not_the_old_bill(job):
    invoice, _ = _confirmed(job)
    with pytest.raises(ValidationError):
        lab_bill.confirm(head(total=D("130")), [{**rows()[1], "amount": D("130")}], "")
    again, created = lab_bill.confirm(head(), rows("new", "new"), "")  # the exact retry still returns it
    assert (again.pk, created, SupplierInvoice.objects.count()) == (invoice.pk, False, 1)


# ---------- 6. expense retries ----------

def test_a_page_key_reused_for_another_patient_saves_nothing_and_says_so(admin, arta):
    a, b = visit(arta), visit(Person.objects.create(first_name="Tjetër", last_name="Sintetik"))
    assert admin.post(url(a), cost(a)).status_code == 302
    response = admin.post(url(b), cost(b))
    assert response.status_code == 200 and not Expense.objects.filter(person=b.person).exists()
    assert admin.post(url(a), cost(a)).status_code == 302 and Expense.objects.count() == 1  # a double press still fine
    c = visit(arta)
    assert admin.post(url(c), cost(c)).status_code == 200  # the same patient, another visit: refused too
