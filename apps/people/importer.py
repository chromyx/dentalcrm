"""Import patients from an Excel or CSV list (a clinic moving to the CRM, plan 2026-12-11 Part 3). Owner only.

Columns (first row, any order, case ignored): first name, last name, phone, email, address, date of birth,
allergies, note, balance, currency.

K1b: every row is remembered by what it says (ImportRow.fingerprint), so importing the same list again changes
nothing. A row is the same patient only with the same first and last name and the same date of birth or e-mail (then
only empty fields are filled in, never overwritten); a new patient when nobody shares its phone, e-mail or name; and
otherwise (a family phone, a namesake, the same e-mail for another name) it waits in Settings → Data → Duplicates for
a person to decide: never joined silently.

Balance (1.7): what the patient still owed in the old program. It becomes one finished visit "Balance from the
previous program" (so Money and Klinika show it as still to pay), once per patient. A negative balance (money paid
in advance) is only written as a note: shortcut: no credit as money yet, add the payment by hand if needed.
Currency: ALL (lek, the default) or EUR.
shortcut: generic columns; map DentalSoft's own column names here once the clinic sends a real export.
"""

import csv
import io
import re
from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _
from openpyxl import load_workbook

from apps.people.management.commands.import_paper_cards import _date, clean_fields

from .models import Note, PatientProfile, Person
from .services import make_patient

COLUMNS = ("first name", "last name", "phone", "email", "address", "date of birth", "allergies", "note", "balance",
           "currency")
BALANCE = "Detyrim nga programi i mëparshëm"  # "balance from the previous program": stored text, the clinics are Albanian
FILLABLE = ("phone", "email", "address", "date_of_birth", "allergies")
# 4.3: the same columns in Albanian (the template a clinic downloads in Albanian has these names).
ALBANIAN = {"emri": "first name", "mbiemri": "last name", "telefoni": "phone", "telefon": "phone", "e-mail": "email",
            "adresa": "address", "datëlindja": "date of birth", "data e lindjes": "date of birth",
            "alergjitë": "allergies", "alergji": "allergies", "shënim": "note", "shënime": "note",
            "detyrimi": "balance", "borxhi": "balance", "monedha": "currency"}
SQ_COLUMNS = ("emri", "mbiemri", "telefoni", "e-mail", "adresa", "datëlindja", "alergjitë", "shënim", "detyrimi", "monedha")


def read(upload):
    """[(row number, row, problems)] for every non-empty row of an .xlsx or .csv upload."""
    name = upload.name.lower()
    if name.endswith(".csv"):
        text = upload.read().decode("utf-8-sig", errors="replace")
        lines = list(csv.reader(io.StringIO(text), dialect=csv.Sniffer().sniff(text[:2000], ",;\t")))
    else:
        lines = list(load_workbook(upload, read_only=True, data_only=True).active.iter_rows(values_only=True))
    if not lines:
        return []
    header = [str(h or "").strip().lower().replace("_", " ") for h in lines[0]]
    header = [ALBANIAN.get(h, h) for h in header]
    result = []
    for number, values in enumerate(lines[1:], start=2):
        raw = {h: v for h, v in zip(header, values) if h}
        if not any(str(v or "").strip() for v in raw.values()):
            continue
        text = {k.replace(" ", "_"): raw.get(k) for k in ("first name", "last name", "phone", "email", "address", "note")}
        row, problems = clean_fields(text)
        try:
            row["date_of_birth"] = _date(raw.get("date of birth"))
        except (ValueError, TypeError):
            row["date_of_birth"] = None
            problems.append("date of birth: not a date")
        row["allergies"] = str(raw.get("allergies") or "").strip()
        try:
            row["balance"] = money(raw.get("balance"))
        except InvalidOperation:
            row["balance"] = None
            problems.append("balance: not an amount")
        currency = str(raw.get("currency") or "ALL").strip().upper()
        row["currency"] = {"LEK": "ALL", "LEKE": "ALL", "LEKË": "ALL", "L": "ALL", "€": "EUR", "EURO": "EUR"}.get(currency, currency)
        if row["currency"] not in ("ALL", "EUR"):
            problems.append("currency: ALL or EUR")
        result.append((number, row, problems))
    return result


def money(value):
    """Decimal from 12000, 12.000, 12 000,50, -3.500 or an Excel number; None when empty."""
    if value in (None, ""):
        return None
    if isinstance(value, (int, float, Decimal)):
        return Decimal(str(value)).quantize(Decimal("0.01"))
    if not str(value).strip():
        return None
    text = re.sub(r"[^\d,.\-]", "", str(value))
    if not re.search(r"\d", text):
        raise InvalidOperation(value)
    whole, _sep, cents = re.fullmatch(r"(-?[\d.,]*?)(?:([.,])(\d{1,2}))?", text).groups()
    return Decimal(re.sub(r"[.,]", "", whole or "0") + "." + (cents or "0")).quantize(Decimal("0.01"))


def add_balance(person, amount, currency):
    """The old program's balance as one finished visit, once per patient (importing twice adds nothing)."""
    from apps.visits.models import Visit, VisitItem
    from apps.visits.services import next_number

    if not amount or VisitItem.objects.filter(visit__person=person, name=BALANCE).exists():
        return
    if amount < 0:
        text = f"{BALANCE}: {-amount} {currency} paguar paraprakisht"  # paid in advance
        if not Note.objects.filter(person=person, text=text).exists():
            Note.objects.create(person=person, text=text)
        return
    visit = Visit.objects.create(person=person, number=next_number(person), status=Visit.Status.DONE,
                                 date=timezone.localdate(), done_at=timezone.now(), currency=currency)
    VisitItem.objects.create(visit=visit, name=BALANCE, unit_price=amount)


def fingerprint(row):
    import hashlib
    import json

    keys = ("first_name", "last_name", "phone", "email", "address", "date_of_birth", "allergies", "note", "balance",
            "currency")
    flat = {k: str(row.get(k) or "").strip().lower() for k in keys}
    return hashlib.sha256(json.dumps(flat, sort_keys=True).encode()).hexdigest()


def _stored(row):
    return {k: (v.isoformat() if hasattr(v, "isoformat") else str(v) if isinstance(v, Decimal) else v)
            for k, v in row.items()}


def _row(data):
    from datetime import date

    row = dict(data)
    row["date_of_birth"] = date.fromisoformat(data["date_of_birth"]) if data.get("date_of_birth") else None
    row["balance"] = Decimal(data["balance"]) if data.get("balance") not in (None, "") else None
    return row


def candidates(row):
    """(the same patient or None, [people who might be: same phone, e-mail or name])."""
    from django.db.models import Q

    people = Person.objects.filter(merged_into__isnull=True)
    name = Q(first_name__iexact=row["first_name"], last_name__iexact=row["last_name"])
    proof = (Q(date_of_birth=row["date_of_birth"]) if row.get("date_of_birth") else Q(pk__in=[])) | (
        Q(email__iexact=row["email"]) if row.get("email") else Q(pk__in=[]))
    same = list(people.filter(name & proof)[:2])
    maybe = (Q(phone=row["phone"]) | Q(phone_alt=row["phone"]) if row.get("phone") else Q(pk__in=[])) | (
        Q(email__iexact=row["email"]) if row.get("email") else Q(pk__in=[])) | name
    return (same[0] if len(same) == 1 else None), list(people.filter(maybe).order_by("pk")[:10])


def apply(person, row):
    """Fill in what the CRM is missing (never overwrite), the note and the old balance, each once."""
    changed = [f for f in FILLABLE if row.get(f) and not getattr(person, f)]
    for f in changed:
        setattr(person, f, row[f])
    if changed:
        person.save()
    if not PatientProfile.all_objects.filter(person=person).exists():
        make_patient(person)
    if row.get("note") and not Note.objects.filter(person=person, text=row["note"]).exists():
        Note.objects.create(person=person, text=row["note"])
    add_balance(person, row.get("balance"), row.get("currency", "ALL"))
    return bool(changed)


def create(row):
    person = Person.objects.create(**{f: row[f] for f in ("first_name", "last_name", *FILLABLE) if row.get(f)})
    apply(person, row)
    return person


@transaction.atomic
def import_rows(rows):
    """Import the rows without problems. Returns {"created", "matched", "review", "again"}: new patients, rows of a
    patient already here (same name and date of birth or e-mail), rows waiting in Duplicates, rows imported before."""
    from django.db import IntegrityError

    from .models import ImportRow

    out = dict.fromkeys(("created", "matched", "review", "again"), 0)
    for number, row, problems in rows:
        if problems:
            continue
        key = fingerprint(row)
        try:
            with transaction.atomic():  # a row already imported (also by another import at the same time): nothing
                record = ImportRow.objects.create(fingerprint=key, number=number, data=_stored(row))
        except IntegrityError:
            out["again"] += 1
            continue
        same, maybe = candidates(row)
        if same is not None:
            apply(same, row)
            record.status, record.person = ImportRow.Status.MATCHED, same
        elif maybe:
            record.status, record.reason = ImportRow.Status.REVIEW, _why(row, maybe)
        else:
            record.status, record.person = ImportRow.Status.CREATED, create(row)
        record.save()
        out[{"matched": "matched", "review": "review", "created": "created"}[record.status]] += 1
    return out


def _why(row, maybe):
    phone = row.get("phone")
    if phone and any(phone in (p.phone, p.phone_alt) for p in maybe):
        return "phone"
    if row.get("email") and any(p.email.lower() == row["email"].lower() for p in maybe if p.email):
        return "email"
    return "name"


@transaction.atomic
def resolve(record, action, user, person=None):
    """Duplicates → an imported row that waits: a new patient, the same as one of its candidates, or set aside."""
    from django.core.exceptions import ValidationError
    from .models import ImportRow

    record = ImportRow.objects.select_for_update().get(pk=record.pk)
    if record.status != ImportRow.Status.REVIEW:
        return record
    row = _row(record.data)
    if action == "create":
        record.status, record.person = ImportRow.Status.CREATED, create(row)
    elif action == "same":
        if person is None or person.pk not in {p.pk for p in candidates(row)[1]}:
            raise ValidationError(_("Choose one of the patients shown."))
        apply(person, row)
        record.status, record.person = ImportRow.Status.LINKED, person
    elif action == "skip":
        record.status = ImportRow.Status.SKIPPED
    else:
        return record
    record.resolved_at, record.resolved_by = timezone.now(), user
    record.save()
    return record


def template(albanian=True):
    """4.3: an empty Excel list with the right column names (first sheet) and how to fill it in (second sheet)."""
    from openpyxl import Workbook
    from openpyxl.styles import Font

    book = Workbook()
    sheet = book.active
    sheet.title = "Pacientët" if albanian else "Patients"
    sheet.append(list(SQ_COLUMNS if albanian else COLUMNS))
    for cell in sheet[1]:
        cell.font = Font(bold=True)
    for column, width in zip("ABCDEFGHIJ", (16, 18, 18, 24, 24, 14, 20, 30, 12, 10)):
        sheet.column_dimensions[column].width = width
    how = book.create_sheet("Udhëzime" if albanian else "How to")
    lines = [
        "Një rresht për çdo pacient, në fletën e parë. Kolonat që mungojnë mund të lihen bosh.",
        "Telefoni: me prefiks (+355 69 …) ose 069 …; datëlindja: 31.12.1980.",
        "Detyrimi: sa i detyrohet pacienti nga programi i vjetër (p.sh. 12000); monedha: ALL ose EUR.",
        "Shembull: Arta | Hoxha | +355 69 555 0101 | | Tiranë | 14.03.1985 | penicilinë | | 12000 | ALL",
        "Cilësimet → Të dhënat → Importo pacientë: së pari Kontrollo listën, pastaj Importo.",
    ] if albanian else [
        "One row per patient, on the first sheet. Columns you do not have can stay empty.",
        "Phone: with the country code (+355 69 …) or 069 …; date of birth: 31.12.1980.",
        "Balance: what the patient still owes from the old program (e.g. 12000); currency: ALL or EUR.",
        "Example: Arta | Hoxha | +355 69 555 0101 | | Tirana | 14.03.1985 | penicillin | | 12000 | ALL",
        "Settings → Data → Import patients: first Check the list, then Import.",
    ]
    for line in lines:
        how.append([line])
    how.column_dimensions["A"].width = 110
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()
