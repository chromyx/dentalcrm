"""1.5 piece 3 (docs/PLAN_LAB_EMAIL.md): the lab's monthly bill (a digital PDF) → clinic costs, after a person checks
every line. Nothing is saved without Save (money rule)."""

import hashlib
import re
from datetime import date
from decimal import Decimal, InvalidOperation

from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.db import transaction
from django.utils.translation import gettext as _

from apps.core.storage import private_storage

from .models import ClinicCost

AMOUNT = re.compile(r"(\d{1,3}(?:[.,\s]\d{3})+|\d+)(?:[.,](\d{2}))?\s*(?:ALL|Lek[eë]?|L|EUR|€)?\s*$", re.I)
DATE = re.compile(r"\b(\d{1,2})[./-](\d{1,2})[./-](\d{2,4})\b")
TOTAL = re.compile(r"\btotal", re.I)


def amount(text):
    m = AMOUNT.search(text.strip())
    if not m:
        return None, text
    whole = re.sub(r"[.,\s]", "", m.group(1))
    try:
        value = Decimal(f"{whole}.{m.group(2) or '00'}")
    except InvalidOperation:
        return None, text
    return value, text[:m.start()].strip()


def parse(text):
    """(lines, total) from the bill's text: a line is any row ending in an amount; a row saying "total" is the bill's
    total. shortcut: generic reading, tuned for the clinic's lab once a real bill arrives."""
    lines, total = [], None
    for row in text.splitlines():
        value, rest = amount(row)
        if value is None or not rest:
            continue
        if TOTAL.search(rest):
            total = value
            continue
        when = None
        d = DATE.search(rest)
        if d:
            day, month, year = (int(x) for x in d.groups())
            try:
                when = date(year + 2000 if year < 100 else year, month, day)
            except ValueError:
                when = None
            rest = (rest[:d.start()] + rest[d.end():]).strip(" -·|")
        lines.append({"date": when, "description": rest[:200], "amount": value})
    return lines, total


def read_pdf(data):
    """The text of a digital PDF ("" for a scanned one: those need typing, or AI reading after the owner's yes)."""
    from io import BytesIO

    from pypdf import PdfReader

    try:
        return "\n".join(page.extract_text() or "" for page in PdfReader(BytesIO(data)).pages)
    except Exception:  # a broken or encrypted PDF reads as empty: the check screen then starts with no lines
        return ""


def keep_pdf(data):
    """Store the bill once (named by its content) and return its path in private storage."""
    path = f"lab-bills/{hashlib.sha256(data).hexdigest()}.pdf"
    if not private_storage().exists(path):
        private_storage().save(path, ContentFile(data))
    return path


def already_saved(pdf_path):
    return ClinicCost.objects.filter(document=pdf_path, archived_at__isnull=True).exists()


@transaction.atomic
def save(rows, currency, kind, pdf_path, bill_date, one_cost=False):
    """One clinic cost per checked line, or one for the whole bill. Returns the costs. The same PDF (same content,
    also when the lab sends it again) is saved as costs only once (A6)."""
    if pdf_path and already_saved(pdf_path):
        raise ValidationError(_("This lab bill was already saved as clinic costs. Nothing was saved."))
    rows = [r for r in rows if r["amount"]]
    if one_cost:
        rows = [{"date": bill_date, "amount": sum(r["amount"] for r in rows),
                 "description": "; ".join(r["description"] for r in rows)[:200]}]
    made = []
    for r in rows:
        cost = ClinicCost(date=r.get("date") or bill_date, kind=kind, description=r["description"][:200],
                          amount=r["amount"], currency=currency)
        if pdf_path:
            cost.document.name = pdf_path
        cost.save()
        made.append(cost)
    return made
