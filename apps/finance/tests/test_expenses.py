"""Patient expenses (C2 started early): groups kept apart, totals per currency, receipts private, archive not delete."""

import io
from decimal import Decimal

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from PIL import Image

from apps.finance.models import Expense
from apps.finance.services import summary
from apps.people.models import Person

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def person():
    return Person.objects.create(first_name="Marta", last_name="Morales")


@pytest.fixture
def logged_in(client, django_user_model):
    client.force_login(django_user_model.objects.create_user("clinic", password="x" * 12))
    return client


def test_summary_keeps_lead_cost_apart_from_travel_and_never_mixes_currencies(person):
    Expense.objects.create(person=person, category="lead", amount=D("18.50"))
    Expense.objects.create(person=person, category="flight", amount=D("120"))
    Expense.objects.create(person=person, category="hotel", amount=D("210"))
    Expense.objects.create(person=person, category="transfer", amount=D("3000"), currency="ALL")
    Expense.objects.create(person=person, category="hotel", amount=D("999"), status="cancelled")
    groups = {g["group"]: g["totals"] for g in summary(person)}
    assert groups == {"acquisition": {"EUR": D("18.50")}, "travel": {"EUR": D("330.00"), "ALL": D("3000.00")}}


def test_add_expense_with_receipt_photo(logged_in, person, settings):
    buf = io.BytesIO()
    Image.new("RGB", (20, 20), "white").save(buf, "JPEG")
    response = logged_in.post(reverse("finance:expense_create", args=[person.pk]), {
        "category": "flight", "description": "Ryanair BGY–TIA", "amount": "129.99", "currency": "EUR", "date": "2026-11-08",
        "status": "paid", "paid_by": "clinic", "supplier": "Ryanair",
        "receipt": SimpleUploadedFile("Boarding pass Marta.jpg", buf.getvalue(), content_type="image/jpeg"),
    })
    assert response.status_code == 302 and response.url.endswith("?tab=money")
    expense = Expense.objects.get()
    assert "Marta" not in expense.receipt.name  # no patient names in stored file names
    receipt = logged_in.get(reverse("finance:expense_receipt", args=[expense.pk]))
    assert receipt["Content-Type"] == "image/jpeg" and receipt["Cache-Control"] == "private, no-store"
    tab = logged_in.get(reverse("people:detail", args=[person.pk]) + "?tab=money").content.decode()
    assert "Ryanair BGY–TIA" in tab


def test_fake_receipt_is_refused(logged_in, person):
    response = logged_in.post(reverse("finance:expense_create", args=[person.pk]), {
        "category": "hotel", "amount": "10", "currency": "EUR", "date": "2026-11-08", "status": "paid", "paid_by": "clinic",
        "receipt": SimpleUploadedFile("receipt.pdf", b"not really a pdf", content_type="application/pdf"),
    })
    assert response.status_code == 200 and not Expense.objects.exists()


def test_archive_keeps_the_record(logged_in, person):
    expense = Expense.objects.create(person=person, category="other", amount=D("5"))
    logged_in.post(reverse("finance:expense_archive", args=[expense.pk]))
    assert not Expense.objects.exists() and Expense.all_objects.filter(pk=expense.pk).exists()


def test_receipt_named_html_cannot_run_as_a_page(logged_in, person):
    """A real image with HTML hidden after it, uploaded as "x.html": stored as a photo, never sent as a web page."""
    buf = io.BytesIO()
    Image.new("RGB", (8, 8), "white").save(buf, "PNG")
    polyglot = buf.getvalue() + b"<script>alert(document.domain)</script>"
    logged_in.post(reverse("finance:expense_create", args=[person.pk]), {
        "category": "hotel", "amount": "10", "currency": "EUR", "date": "2026-11-08", "status": "paid", "paid_by": "clinic",
        "receipt": SimpleUploadedFile("x.html", polyglot, content_type="text/html"),
    })
    expense = Expense.objects.get()
    assert expense.receipt.name.endswith(".jpg")  # re-saved as a plain photo: the hidden HTML is gone too
    assert logged_in.get(reverse("finance:expense_receipt", args=[expense.pk]))["Content-Type"] == "image/jpeg"


def test_old_receipt_with_unsafe_name_is_only_downloaded(logged_in, person):
    from django.core.files.base import ContentFile

    expense = Expense.objects.create(person=person, category="other", amount=D("1"), currency="EUR")
    expense.receipt.save("old.html", ContentFile(b"<script>alert(1)</script>"))
    response = logged_in.get(reverse("finance:expense_receipt", args=[expense.pk]))
    assert response["Content-Type"] == "application/octet-stream" and response["Content-Disposition"].startswith("attachment")
