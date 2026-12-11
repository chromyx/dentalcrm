"""Import patients from an Excel or CSV list (a clinic moving to the CRM, plan 2026-12-11 Part 3). Owner only.

Columns (first row, any order, case ignored): first name, last name, phone, email, address, date of birth,
allergies, note. A patient already in the CRM (same phone or email, else same name) is not created again: only
empty fields are filled in, so importing the same list twice changes nothing.
"""

import csv
import io

from django.db import transaction
from openpyxl import load_workbook

from apps.people.management.commands.import_paper_cards import _date, clean_fields, existing_person

from .models import Note, PatientProfile, Person
from .services import make_patient

COLUMNS = ("first name", "last name", "phone", "email", "address", "date of birth", "allergies", "note")
FILLABLE = ("phone", "email", "address", "date_of_birth", "allergies")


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
        result.append((number, row, problems))
    return result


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
    return created, updated
