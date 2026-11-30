"""Bring the old paper patient cards (photos) into the CRM, from one checked Excel list.

One row per patient: First name, Last name, Phone, Email, Address, Age, Card date, Paid, Currency, Paid on,
Card photos, Preventiv photos, Note. Photo cells hold file names from the photos folder, separated by commas.
Each row becomes a patient (or finds the existing one by phone or email, else by exact name), the card photos go into
Documents → Medical history, the preventiv photos into Documents → Quotations, and a paid amount becomes a
payment on its date. Running it twice adds nothing twice.

    python manage.py import_paper_cards cards.xlsx photos/          # check only: lists problems, changes nothing
    python manage.py import_paper_cards cards.xlsx photos/ --apply  # import
"""

import re

import phonenumbers
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

from django.core.exceptions import ValidationError
from django.core.files import File
from django.core.management.base import BaseCommand, CommandError
from django.core.validators import validate_email
from django.db import transaction
from openpyxl import load_workbook

from apps.audit import recorder
from apps.documents.models import Document
from apps.documents.services import store
from apps.finance.models import Payment
from apps.people.models import Note, PatientProfile, Person
from apps.people.services import find_duplicates, make_patient, normalize_phone

CARD_SOURCE = "Old paper card"


def _phone(raw):
    """Numbers written without a country code: Albanian when that is a real number (069…), else Italian (351…)."""
    raw = raw.strip()
    for region in ("AL", "IT"):
        try:
            number = normalize_phone(raw, region)
        except ValidationError:
            continue
        if not raw or raw.startswith(("+", "00")) or phonenumbers.is_valid_number(phonenumbers.parse(number)):
            return number
    raise ValidationError("not a real Albanian or Italian number, write it with + and the country code")


def _date(value):
    if value in (None, ""):
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    parts = re.split(r"[./\-\s]+", str(value).strip())
    if len(parts) == 3:
        day, month, year = (int(p) for p in (parts if len(parts[0]) <= 2 else reversed(parts)))
        return date(year + 2000 if year < 100 else year, month, day)
    raise ValueError


def _files(cell, folder):
    names = [n.strip() for n in re.split(r"[,;\n]+", str(cell or "")) if n.strip()]
    return [folder / n for n in names]


def read_rows(path, folder):
    """[(row number, values dict, problems list)] for every non-empty row."""
    sheet = load_workbook(path, data_only=True).active
    rows = sheet.iter_rows(values_only=True)
    header = [str(h or "").strip().lower() for h in next(rows)]
    result = []
    for number, values in enumerate(rows, start=2):
        raw = {h: v for h, v in zip(header, values) if h}
        if not any(str(v or "").strip() for v in raw.values()):
            continue
        text = {h: str(v).strip() if v is not None else "" for h, v in raw.items()}
        problems, row = [], {
            "first_name": text.get("first name", ""), "last_name": text.get("last name", ""),
            "address": text.get("address", ""), "age": text.get("age", ""), "note": text.get("note", ""),
        }
        if not (row["first_name"] or row["last_name"]):
            problems.append("no name")
        try:
            row["phone"] = _phone(text.get("phone", ""))
        except ValidationError as exc:
            row["phone"] = ""
            problems.append(f"phone: {exc.messages[0]}")
        row["email"] = text.get("email", "").lower()
        try:
            if row["email"]:
                validate_email(row["email"])
        except ValidationError:
            problems.append("email: not an email address")
        for key, column in (("card_date", "card date"), ("paid_on", "paid on")):
            try:
                row[key] = _date(raw.get(column))
            except (ValueError, TypeError):
                row[key] = None
                problems.append(f"{column}: not a date")
        row["paid"] = None
        if text.get("paid"):
            try:
                row["paid"] = Decimal(text["paid"].replace("€", "").replace(" ", "").replace(",", "."))
                if row["paid"] <= 0:
                    raise InvalidOperation
            except InvalidOperation:
                problems.append("paid: not an amount")
            currency = {"": "EUR", "€": "EUR", "EURO": "EUR", "LEK": "ALL", "LEKE": "ALL"}.get(
                text.get("currency", "").upper(), text.get("currency", "").upper())
            if currency not in ("EUR", "ALL"):
                problems.append("currency: EUR or ALL")
            row["currency"] = currency
            row["paid_on"] = row["paid_on"] or row["card_date"]
            if row["paid_on"] is None:
                problems.append("paid: no date (Paid on or Card date)")
        row["card_photos"] = _files(raw.get("card photos"), folder)
        row["preventiv_photos"] = _files(raw.get("preventiv photos"), folder)
        problems += [f"photo not found: {p.name}" for p in row["card_photos"] + row["preventiv_photos"] if not p.is_file()]
        result.append((number, row, problems))
    return result


def existing_person(row):
    if row["phone"] or row["email"]:
        return find_duplicates(phone=row["phone"], email=row["email"]).first()
    return Person.all_objects.filter(first_name__iexact=row["first_name"], last_name__iexact=row["last_name"],
                                     merged_into__isnull=True).first()


@transaction.atomic
def import_row(row):
    """Returns (person, created)."""
    person = existing_person(row)
    created = person is None
    if created:
        person = Person.objects.create(first_name=row["first_name"], last_name=row["last_name"], phone=row["phone"],
                                       email=row["email"], address=row["address"])
    else:
        for field in ("phone", "email", "address"):  # fill what the CRM is missing, never overwrite
            if row[field] and not getattr(person, field):
                setattr(person, field, row[field])
        person.save()
    if not PatientProfile.all_objects.filter(person=person).exists():
        profile = make_patient(person)
        profile.journey_stage = PatientProfile.Journey.COMPLETED  # treated already; a new visit makes them Returning
        profile.save()
    facts = [CARD_SOURCE + (f" dated {row['card_date']:%d.%m.%Y}" if row["card_date"] else "") + "."]
    if row["age"]:
        facts.append(f"Age {row['age']} on the card.")
    if row["note"]:
        facts.append(row["note"])
    text = " ".join(facts)
    if not Note.objects.filter(person=person, text=text).exists():
        Note.objects.create(person=person, text=text)
    for paths, folder in ((row["card_photos"], Document.Folder.MEDICAL),
                          (row["preventiv_photos"], Document.Folder.QUOTATIONS)):
        for path in paths:
            with path.open("rb") as handle:
                store(person, File(handle, name=path.name), folder, notes=CARD_SOURCE, date=row["card_date"])
    if row["paid"] is not None:
        Payment.objects.get_or_create(
            person=person, amount=row["paid"], currency=row["currency"], date=row["paid_on"],
            defaults={"method": Payment.Method.OTHER, "note": CARD_SOURCE},
        )
    return person, created


class Command(BaseCommand):
    help = "Import patients from the old paper cards: a checked Excel list and a folder of photos."

    def add_arguments(self, parser):
        parser.add_argument("excel")
        parser.add_argument("photos")
        parser.add_argument("--apply", action="store_true", help="Import (without it, only check and report).")

    def handle(self, excel, photos, apply, **options):
        folder = Path(photos)
        if not folder.is_dir():
            raise CommandError(f"No photos folder at {folder}")
        rows = read_rows(excel, folder)
        bad = [(n, p) for n, _row, p in rows if p]
        for number, problems in bad:
            self.stdout.write(self.style.ERROR(f"Row {number}: " + "; ".join(problems)))
        good = [(n, row) for n, row, p in rows if not p]
        if not apply:
            for number, row in good:
                found = existing_person(row)
                self.stdout.write(f"Row {number}: {row['first_name']} {row['last_name']} — "
                                  + (f"already in the CRM (#{found.pk}), photos and payment added there" if found else "new patient"))
            self.stdout.write(f"{len(good)} rows ready, {len(bad)} with problems. Nothing changed; add --apply to import.")
            return
        made = 0
        with recorder.system():
            for _number, row in good:
                made += import_row(row)[1]
        self.stdout.write(self.style.SUCCESS(
            f"Imported {len(good)} rows ({made} new patients). {len(bad)} rows skipped, fix them and run again."))
