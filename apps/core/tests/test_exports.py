"""Exports: every table as safe CSV, everything about one patient in a ZIP, administrators only."""

import io
import zipfile
from decimal import Decimal

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from PIL import Image

from apps.core.exports import table_csv
from apps.documents import services as documents
from apps.finance.models import Payment
from apps.marketing.models import MetaConnection
from apps.people.models import Person
from apps.visits.models import Visit, VisitItem

pytestmark = pytest.mark.django_db


@pytest.fixture
def staff(client, django_user_model):
    client.force_login(django_user_model.objects.create_user("admin2", password="x" * 12, is_staff=True, is_superuser=True))
    return client


def test_csv_neutralises_formulas_and_never_contains_keys():
    Person.objects.create(first_name="=HYPERLINK(1)", last_name="-5")
    conn = MetaConnection.get()
    conn.set_token("super-secret-token")
    conn.save()
    text = table_csv(Person)
    assert "'=HYPERLINK(1)" in text  # a formula becomes plain text
    assert "'-5" not in text and "-5" in text  # a plain negative number stays a number
    assert "super-secret-token" not in table_csv(MetaConnection) and "token_encrypted" not in table_csv(MetaConnection)


def test_everything_zip_and_data_page(staff):
    Person.objects.create(first_name="Anna")
    page = staff.get(reverse("core:data")).content.decode()
    assert "Download everything" in page
    response = staff.get(reverse("core:data"), {"download": "all"})
    with zipfile.ZipFile(io.BytesIO(b"".join(response.streaming_content))) as zf:
        assert "people/person.csv" in zf.namelist() and "Anna" in zf.read("people/person.csv").decode("utf-8-sig")


def test_patient_zip_has_data_files_and_pdfs(staff):
    person = Person.objects.create(first_name="Giulia", last_name="Bianchi")
    buf = io.BytesIO()
    Image.new("RGB", (40, 40), "red").save(buf, "JPEG")
    documents.store(person, SimpleUploadedFile("Smile 1.jpg", buf.getvalue()), "before")
    visit = Visit.objects.create(person=person, number=1, status="done")
    VisitItem.objects.create(visit=visit, name="Implant", unit_price=Decimal("300"))
    Payment.objects.create(person=person, amount=Decimal("300"))
    response = staff.get(reverse("core:patient_export", args=[person.pk]))
    with zipfile.ZipFile(io.BytesIO(b"".join(response.streaming_content))) as zf:
        names = zf.namelist()
    assert "data/person.csv" in names and "MANIFEST.txt" in names and "visits/visit_1.pdf" in names
    assert any(n.startswith("documents/before/") and n.endswith(".jpg") for n in names)
    assert any(n.startswith("receipts/") for n in names)


def test_exports_are_for_administrators_only(client, django_user_model):
    client.force_login(django_user_model.objects.create_user("plain", password="x" * 12))
    person = Person.objects.create(first_name="X")
    assert client.get(reverse("core:data")).status_code == 403  # ID9: "ask an administrator"
    assert client.get(reverse("core:patient_export", args=[person.pk])).status_code == 403


def test_links_that_open_without_login_stay_out_of_the_export():
    from apps.clinic.models import Receipt
    from apps.core.exports import _fields
    from apps.gcal.models import GoogleConnection

    assert "feed_token" not in [f.name for f in _fields(GoogleConnection)]
    assert "token" not in [f.name for f in _fields(Receipt)]
