"""Old paper cards: one checked Excel list + photos become patients, documents and payments; twice adds nothing."""

from datetime import date
from decimal import Decimal

import pytest
from django.core.management import call_command
from openpyxl import Workbook, load_workbook
from PIL import Image

from apps.documents.models import Document
from apps.finance.models import Payment
from apps.people.models import Note, PatientProfile, Person

pytestmark = pytest.mark.django_db

HEADER = ["First name", "Last name", "Phone", "Address", "Age", "Card date", "Paid", "Currency", "Paid on",
          "Card photos", "Preventiv photos", "Note"]


def setup_files(tmp_path, rows):
    photos = tmp_path / "photos"
    photos.mkdir()
    for i, color in enumerate(["white", "gray", "black"], start=1):
        Image.new("RGB", (800, 1100), color).save(photos / f"IMG_{i}.jpg")
    book = Workbook()
    book.active.append(HEADER)
    for row in rows:
        book.active.append(row)
    book.save(tmp_path / "cards.xlsx")
    return str(tmp_path / "cards.xlsx"), str(photos)


AGRON = ["Agron", "Veizi", "0049 0177 9663611", "Arndt Str. 19, 42327 Wuppertal", 65, "24.04.2026", "900", "€", "",
         "IMG_1.jpg, IMG_2.jpg", "IMG_3.jpg", ""]


def test_check_only_changes_nothing(tmp_path, capsys):
    call_command("import_paper_cards", *setup_files(tmp_path, [AGRON]))
    assert not Person.objects.exists()
    assert "1 rows ready, 0 with problems" in capsys.readouterr().out


def test_imports_patient_photos_and_payment_once(tmp_path):
    files = setup_files(tmp_path, [AGRON])
    call_command("import_paper_cards", *files, "--apply")
    call_command("import_paper_cards", *files, "--apply")  # twice: nothing doubled
    person = Person.objects.get()
    assert (person.first_name, person.phone, person.address) == ("Agron", "+491779663611", AGRON[3])
    assert PatientProfile.objects.get(person=person).journey_stage == "completed"
    assert Note.objects.get(person=person).text == "Old paper card dated 24.04.2026. Age 65 on the card."
    folders = sorted(Document.objects.filter(person=person).values_list("folder", flat=True))
    assert folders == ["medical", "medical", "quotations"]
    assert Document.objects.filter(person=person, taken_on=date(2026, 4, 24)).count() == 3
    payment = Payment.objects.get(person=person)
    assert (payment.amount, payment.currency, payment.date, payment.amount_eur) == (
        Decimal("900"), "EUR", date(2026, 4, 24), Decimal("900.00"))


def test_existing_person_is_reused_by_phone(tmp_path):
    known = Person.objects.create(first_name="Agron", last_name="V.", phone="+491779663611")
    call_command("import_paper_cards", *setup_files(tmp_path, [AGRON]), "--apply")
    assert Person.objects.get() == known
    assert PatientProfile.objects.filter(person=known).exists()


def test_bad_rows_are_skipped_and_reported(tmp_path, capsys):
    rows = [AGRON, ["", "", "12", "", "", "", "abc", "USD", "", "missing.jpg", "", ""]]
    call_command("import_paper_cards", *setup_files(tmp_path, rows), "--apply")
    out = capsys.readouterr().out
    assert "Row 3: no name; phone:" in out and "paid: not an amount" in out and "photo not found: missing.jpg" in out
    assert Person.objects.count() == 1


def test_crop_card_tops(tmp_path):
    _, photos = setup_files(tmp_path, [])
    call_command("crop_card_tops", photos, str(tmp_path / "tops"))
    top = Image.open(tmp_path / "tops" / "IMG_1.jpg")
    assert top.height < top.width and top.width <= 700


def test_phone_without_country_code_is_albanian_or_italian(tmp_path):
    rows = [["Carmelina", "Colli", "351 8035083", "Alba (CN)", "", "", "", "", "", "IMG_1.jpg", "", "",
             "Carmelina72colli@gmail.com"],
            ["Arta", "Hoxha", "069 123 4567", "", "", "", "", "", "", "IMG_2.jpg", "", "", ""],
            ["Bad", "Number", "1234567", "", "", "", "", "", "", "IMG_3.jpg", "", "", ""]]
    path, photos = setup_files(tmp_path, rows)
    book = load_workbook(path)
    book.active.cell(1, 13, "Email")
    book.save(path)
    call_command("import_paper_cards", path, photos, "--apply")
    people = {p.last_name: p for p in Person.objects.all()}
    assert (people["Colli"].phone, people["Colli"].email) == ("+393518035083", "carmelina72colli@gmail.com")
    assert people["Hoxha"].phone == "+355691234567"
    assert "Number" not in people


def test_other_photos_column_goes_to_documents_other(tmp_path):
    header = HEADER[:-1] + ["Other photos", "Note"]
    excel, photos = setup_files(tmp_path, [])
    book = Workbook()
    book.active.append(header)
    book.active.append(AGRON[:10] + ["", "IMG_3.jpg", ""])
    book.save(excel)
    call_command("import_paper_cards", excel, photos, "--apply")
    folders = sorted(Document.objects.values_list("folder", flat=True))
    assert folders == ["medical", "medical", "other"]
