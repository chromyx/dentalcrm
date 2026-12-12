"""Import patients from an Excel or CSV list (a clinic moving to the CRM, plan 2026-12-11 Part 3). Owner only.

Columns (first row, any order, case ignored): first name, last name, phone, email, address, date of birth,
allergies, note, balance, currency. A patient already in the CRM (same phone or email, else same name) is not created again: only
empty fields are filled in, so importing the same list twice changes nothing.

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
from openpyxl import load_workbook

from apps.people.management.commands.import_paper_cards import _date, clean_fields, existing_person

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


@transaction.atomic
def import_rows(rows):
    """Import the rows without problems. Returns (created, updated)."""
    created = updated = 0
    for _number, row, problems in rows:
        if problems:
            continue
        person = existing_person(row)
        if person is None:
            person = Person.objects.create(**{f: row[f] for f in ("first_name", "last_name", *FILLABLE) if row[f]})
            created += 1
        else:
            changed = [f for f in FILLABLE if row[f] and not getattr(person, f)]  # fill in, never overwrite
            for f in changed:
                setattr(person, f, row[f])
            if changed:
                person.save()
                updated += 1
        if not PatientProfile.all_objects.filter(person=person).exists():
            make_patient(person)
        if row["note"] and not Note.objects.filter(person=person, text=row["note"]).exists():
            Note.objects.create(person=person, text=row["note"])
        add_balance(person, row.get("balance"), row.get("currency", "ALL"))
    return created, updated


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
