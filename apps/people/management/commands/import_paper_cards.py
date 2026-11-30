"""Bring the old paper patient cards (photos) into the CRM, from one checked Excel list.

One row per patient: First name, Last name, Phone, Email, Address, Age, Card date, Paid, Currency, Paid on,
Card photos, Preventiv photos, Other photos (optional), Note. Photo cells hold file names from the photos folder,
separated by commas. Each row becomes a patient (or finds the existing one by phone or email, else by exact name), the
card photos go into Documents → Medical history, the preventiv photos into Documents → Quotations, other photos into
Documents → Other, and a paid amount becomes a payment on its date. Running it twice adds nothing twice.

    python manage.py import_paper_cards cards.xlsx photos/          # check only: lists problems, changes nothing
    python manage.py import_paper_cards cards.xlsx photos/ --apply  # import
"""

import re
from contextlib import contextmanager

import phonenumbers
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

from django.core.exceptions import ValidationError
from django.core.files import File
from django.core.management.base import BaseCommand, CommandError
from django.core.validators import validate_email
from django.db import transaction
from django.utils.translation import gettext as _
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
    raise ValidationError(_("not a real Albanian or Italian number, write it with + and the country code"))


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


FIELDS = ("first_name", "last_name", "phone", "email", "address", "age", "card_date", "paid", "currency", "paid_on",
          "note")


def clean_fields(text, dates=None):
    """Check one patient's fields (text values; `dates` may hold real dates from Excel cells).

    Returns (row, problems): row has the CRM values (phone in E.164, dates, Decimal paid), problems is a list of
    short messages. Shared by the Excel import and the Old paper files review screen."""
    dates = dates or {}
    text = {k: str(v).strip() if v is not None else "" for k, v in text.items()}
    problems, row = [], {
        "first_name": text.get("first_name", ""), "last_name": text.get("last_name", ""),
        "address": text.get("address", ""), "age": text.get("age", ""), "note": text.get("note", ""),
    }
    if not (row["first_name"] or row["last_name"]):
        problems.append(_("no name"))
    try:
        row["phone"] = _phone(text.get("phone", ""))
    except ValidationError as exc:
        row["phone"] = ""
        problems.append(_("phone: %(problem)s") % {"problem": exc.messages[0]})
    row["email"] = text.get("email", "").lower()
    try:
        if row["email"]:
            validate_email(row["email"])
    except ValidationError:
        problems.append(_("email: not an email address"))
    for key, label in (("card_date", _("card date")), ("paid_on", _("paid on"))):
        try:
            row[key] = _date(dates.get(key, text.get(key)))
        except (ValueError, TypeError):
            row[key] = None
            problems.append(_("%(field)s: not a date") % {"field": label})
    row["paid"], row["currency"] = None, ""
    if text.get("paid"):
        try:
            row["paid"] = Decimal(text["paid"].replace("€", "").replace(" ", "").replace(",", "."))
            if row["paid"] <= 0:
                raise InvalidOperation
        except InvalidOperation:
            row["paid"] = None
            problems.append(_("paid: not an amount"))
        currency = {"": "EUR", "€": "EUR", "EURO": "EUR", "LEK": "ALL", "LEKE": "ALL"}.get(
            text.get("currency", "").upper(), text.get("currency", "").upper())
        if currency not in ("EUR", "ALL"):
            problems.append(_("currency: EUR or ALL"))
        row["currency"] = currency
        row["paid_on"] = row["paid_on"] or row["card_date"]
        if row["paid_on"] is None:
            problems.append(_("paid: no date (Paid on or Card date)"))
    return row, problems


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
        text = {key: raw.get(key.replace("_", " ")) for key in FIELDS}
        row, problems = clean_fields(text, dates={"card_date": raw.get("card date"), "paid_on": raw.get("paid on")})
        row["card_photos"] = _files(raw.get("card photos"), folder)
        row["preventiv_photos"] = _files(raw.get("preventiv photos"), folder)
        row["other_photos"] = _files(raw.get("other photos"), folder)
        problems += [f"photo not found: {p.name}" for p in
                     row["card_photos"] + row["preventiv_photos"] + row["other_photos"] if not p.is_file()]
        result.append((number, row, problems))
    return result


@contextmanager
def _opened(item):
    """A photo to store: a path on disk (Excel import) or a stored paper file photo (Old paper files page)."""
    if isinstance(item, Path):
        with item.open("rb") as handle:
            yield File(handle, name=item.name)
    else:  # a PaperFilePhoto: keep the phone's file name, as an upload would
        with item.file.open("rb") as handle:
            yield File(handle, name=item.original_filename or Path(item.file.name).name)


def existing_person(row):
    if row["phone"] or row["email"]:
        return find_duplicates(phone=row["phone"], email=row["email"]).first()
    return Person.all_objects.filter(first_name__iexact=row["first_name"], last_name__iexact=row["last_name"],
                                     merged_into__isnull=True).first()


@transaction.atomic
def import_row(row):
    """Returns (person, created). Photo lists hold paths or stored files; used by the Old paper files Approve too."""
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
    for items, folder in ((row["card_photos"], Document.Folder.MEDICAL),
                          (row["preventiv_photos"], Document.Folder.QUOTATIONS),
                          (row.get("other_photos", ()), Document.Folder.OTHER)):
        for item in items:
            with _opened(item) as upload:
                store(person, upload, folder, notes=CARD_SOURCE, date=row["card_date"])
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
