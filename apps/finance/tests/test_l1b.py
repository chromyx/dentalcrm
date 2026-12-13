"""L1b (docs/kartela/ROADMAP.md §L1, Claude_L1.md): a lab job (supplier, job reference, patient, doctor, treatment, due
date) whose progress is apart from its payment, and the lab's bill reconciled before anything is saved: lines matched
to the costs already recorded (both kinds), ambiguous or mismatched lines left to a person, only new lines created
(unpaid), the total compared but never counted, one bill per supplier and number even when confirmed twice or by two
people at once. Synthetic data, fixed dates."""

from datetime import date
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from weasyprint import HTML

from apps.clinic.models import Doctor
from apps.core.models import ExchangeRate
from apps.finance import lab_bill, ledger, services
from apps.finance.models import ClinicCost, CostMethod, Expense, SupplierInvoice
from apps.people.models import Person

pytestmark = pytest.mark.django_db
D = Decimal
DAY = date(2026, 3, 31)
TEXT = "Laboratori Sintetik\nFatura nr 2026/14\n05.03.2026 Arta kurore J-101 80,00\n09.03.2026 Ben urë J-102 40,00\nTotali 120,00"


@pytest.fixture
def job():
    """The €80 lab job already recorded on Arta's file, not paid yet."""
    ExchangeRate.objects.create(all_per_eur=D("100"))
    arta = Person.objects.create(first_name="Arta", last_name="Sintetike")
    return Expense.objects.create(person=arta, category="lab", amount=D("80"), currency="EUR", date=date(2026, 3, 5),
                                  supplier="Laboratori Sintetik", reference="J-101", description="Kurorë 16",
                                  doctor=Doctor.objects.create(name="Gelda Sintetike"), due_date=date(2026, 3, 12),
                                  job_status=Expense.Job.ORDERED, status=Expense.Status.PLANNED)


@pytest.fixture
def admin(client, django_user_model):
    client.force_login(django_user_model.objects.create_user("admin", password="x" * 12, is_staff=True))
    return client


def head(**extra):
    return {"supplier": "Laboratori Sintetik", "number": "2026/14", "date": DAY, "currency": "EUR",
            "total": D("120"), "kind": "Laborator", **extra}


def rows(first="", second="new"):
    return [{"date": date(2026, 3, 5), "description": "Arta kurore", "reference": "J-101", "amount": D("80"), "choice": first},
            {"date": date(2026, 3, 9), "description": "Ben urë", "reference": "J-102", "amount": D("40"), "choice": second}]


def test_the_bill_is_read_with_its_number_and_references():
    lines, total = lab_bill.parse(TEXT)
    assert [(r["reference"], r["amount"]) for r in lines] == [("J-101", D("80.00")), ("J-102", D("40.00"))]
    assert total == D("120.00") and lab_bill.number(TEXT) == "2026/14"


def test_a_lab_job_moves_apart_from_its_payment(job):
    job.job_status = Expense.Job.DELIVERED
    job.save()
    assert job.status == Expense.Status.PLANNED and job.paid_on is None  # delivered, still owed
    assert services.cost_report(None, None)["owed"] == [
        {"supplier": "Laboratori Sintetik", "currency": "EUR", "amount": D("80")}]


def test_the_existing_job_is_suggested_by_its_reference(job):
    options, suggested, warning = lab_bill.candidates(rows()[0], "laboratori  sintetik", "EUR")
    assert options == [job] and suggested == f"expense:{job.pk}" and not warning
    assert lab_bill.candidates(rows()[1], "Laboratori Sintetik", "EUR")[1] == "new"


def test_acceptance_80_existing_plus_40_new_is_120_once_even_confirmed_twice(job):
    choice = f"expense:{job.pk}"
    invoice, created = lab_bill.confirm(head(), rows(choice), "lab-bills/x.pdf")
    again, created_again = lab_bill.confirm(head(), rows(choice), "lab-bills/x.pdf")
    assert (created, created_again, again.pk) == (True, False, invoice.pk)
    assert SupplierInvoice.objects.count() == 1
    linked = [*invoice.expenses.all(), *invoice.costs.all()]
    assert sorted(c.amount for c in linked) == [D("40"), D("80")] and sum(c.amount for c in linked) == D("120")
    assert ClinicCost.objects.count() == 1 and Expense.objects.count() == 1  # two costs in all
    new = ClinicCost.objects.get()
    assert (new.status, new.method, new.supplier, new.reference) == ("planned", "", "Laboratori Sintetik", "J-102")
    job.refresh_from_db()
    assert (job.status, job.paid_on, job.amount) == ("planned", None, D("80"))  # linking changed nothing else
    assert ledger.day_totals(DAY) == {} and ledger.day_totals(date.today()) == {}  # no cash until really paid


def test_ambiguous_lines_wait_for_a_person(job):
    Expense.objects.create(person=job.person, category="lab", amount=D("40"), currency="EUR", date=date(2026, 3, 1),
                           supplier="Laboratori Sintetik", status=Expense.Status.PLANNED)
    ClinicCost.objects.create(kind="Lab", amount=D("40"), currency="EUR", date=date(2026, 3, 2), status="planned")
    row = {**rows()[1], "reference": ""}
    options, suggested, warning = lab_bill.candidates(row, "Laboratori Sintetik", "EUR")
    assert len(options) == 2 and suggested == "" and warning  # an Expense and a clinic cost: both kinds offered
    with pytest.raises(ValidationError):
        lab_bill.confirm(head(), [rows(f"expense:{job.pk}")[0], {**row, "choice": ""}], "")
    assert not SupplierInvoice.objects.exists()


def test_a_reference_with_another_amount_is_not_linked(job):
    row = {**rows()[0], "amount": D("85")}
    assert lab_bill.candidates(row, "Laboratori Sintetik", "EUR")[1] == ""
    with pytest.raises(ValidationError):
        lab_bill.confirm(head(total=D("125")), [{**row, "choice": f"expense:{job.pk}"}, rows()[1]], "")
    assert not SupplierInvoice.objects.exists() and not ClinicCost.objects.exists()


def test_lines_and_total_must_agree_unless_the_difference_was_checked(job):
    with pytest.raises(ValidationError):
        lab_bill.confirm(head(total=D("130")), rows(f"expense:{job.pk}"), "")
    invoice, created = lab_bill.confirm(head(total=D("130"), accept=True), rows(f"expense:{job.pk}"), "")
    assert created and invoice.total == D("130")
    assert sum(c.amount for c in [*invoice.expenses.all(), *invoice.costs.all()]) == D("120")  # the lines, not the total


def test_a_cost_is_on_one_bill_only_and_a_patient_paid_cost_never(job):
    lab_bill.confirm(head(), rows(f"expense:{job.pk}"), "")
    with pytest.raises(ValidationError):
        lab_bill.confirm(head(number="2026/15"), rows(f"expense:{job.pk}", "skip"), "")
    direct = Expense.objects.create(person=job.person, category="lab", amount=D("40"), currency="EUR", date=DAY,
                                    paid_by=Expense.PaidBy.PATIENT, method=CostMethod.CASH)
    assert direct not in lab_bill.candidates(rows()[1], "", "EUR")[0]
    with pytest.raises(ValidationError):
        lab_bill.confirm(head(number="2026/16", total=None), [{**rows()[1], "choice": f"expense:{direct.pk}"}], "")


def test_unreadable_bill_needs_typed_lines():
    with pytest.raises(ValidationError):
        lab_bill.confirm(head(), [], "")


def test_the_page_matches_then_confirms_once_with_the_pdf_kept_private(admin, job):
    pdf = HTML(string="<pre>" + TEXT + "</pre>").write_pdf()
    admin.post(reverse("finance:lab_bill"), {"pdf": SimpleUploadedFile("bill.pdf", pdf, "application/pdf")})
    page = admin.get(reverse("finance:lab_bill")).content.decode()
    assert "2026/14" in page and "J-101" in page and not SupplierInvoice.objects.exists()
    data = {"supplier": "Laboratori Sintetik", "number": "2026/14", "bill_date": "2026-03-31", "currency": "EUR",
            "total": "120", "kind": "Laborator", "date": ["2026-03-05", "2026-03-09"],
            "description": ["Arta kurore", "Ben urë"], "reference": ["J-101", "J-102"], "amount": ["80", "40"]}
    page = admin.post(reverse("finance:lab_bill"), {**data, "action": "match", "choice": ["", ""]}).content.decode()
    assert f'value="expense:{job.pk}" selected' in page  # suggested from the reference
    assert admin.post(reverse("finance:lab_bill"), {**data, "action": "save",
                                                    "choice": [f"expense:{job.pk}", "new"]}).status_code == 302
    invoice = SupplierInvoice.objects.get()
    assert invoice.document.name.startswith("lab-bills/") and ClinicCost.objects.get().document.name == invoice.document.name
    assert admin.get(reverse("finance:cost_document", args=[ClinicCost.objects.get().pk])).status_code == 200
    # the same PDF again: warned, and confirming it again saves nothing new
    admin.post(reverse("finance:lab_bill"), {"pdf": SimpleUploadedFile("bill.pdf", pdf, "application/pdf")})
    admin.post(reverse("finance:lab_bill"), {**data, "action": "save", "choice": ["new", "new"]})
    assert SupplierInvoice.objects.count() == 1 and ClinicCost.objects.count() == 1


@pytest.mark.django_db(transaction=True)
def test_two_people_confirming_at_once_save_one_bill():
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    from django.db import connections

    person = Person.objects.create(first_name="Besa", last_name="Paralele")
    job = Expense.objects.create(person=person, category="lab", amount=D("80"), currency="EUR", date=DAY,
                                 supplier="Laboratori Sintetik", reference="J-101", status=Expense.Status.PLANNED)
    ready = Barrier(2, timeout=15)

    def submit():
        try:
            ready.wait()
            return lab_bill.confirm(head(), rows(f"expense:{job.pk}"), "")[0].pk
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        first, second = [pool.submit(submit) for _ in range(2)]
        assert first.result() == second.result()
    assert SupplierInvoice.objects.count() == 1 and ClinicCost.objects.count() == 1
