"""1.5 piece 3 (docs/PLAN_LAB_EMAIL.md): the lab's monthly bill (a digital PDF) → clinic costs, after a person checks
every line. Nothing is saved without Save (money rule).

L1b: reconcile first. Each line is matched to the costs already recorded (a patient's lab job, an Expense, or a clinic
cost) by supplier, reference, amount and currency; a person links it, makes it a new cost or leaves it out. Confirming
saves one SupplierInvoice per supplier and number: the linked costs point at it, only the new lines become costs (not
paid yet: no cash moves until someone pays them), and the bill's total is compared, never counted."""

import hashlib
import re
from datetime import date
from decimal import Decimal, InvalidOperation

from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.db import IntegrityError, transaction
from django.utils.translation import gettext as _

from apps.core.storage import private_storage

from .models import ClinicCost, Expense, SupplierInvoice

AMOUNT = re.compile(r"(\d{1,3}(?:[.,\s]\d{3})+|\d+)(?:[.,](\d{2}))?\s*(?:ALL|Lek[eë]?|L|EUR|€)?\s*$", re.I)
DATE = re.compile(r"\b(\d{1,2})[./-](\d{1,2})[./-](\d{2,4})\b")
TOTAL = re.compile(r"\btotal", re.I)
# shortcut: generic patterns for a job reference ("J-104", "KT4821") and the invoice number; tune on a real bill
REF = re.compile(r"\b([A-Z]{1,5}-?\d{2,8})\b")
NUMBER = re.compile(r"(?:fatur[ae]?|invoice|nr|no)\.?\s*(?:nr\.?|no\.?)?\s*[:#]?\s*([A-Z0-9][A-Z0-9/-]{1,30})", re.I)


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
        if NUMBER.match(rest):
            continue  # "Fatura nr 2026/14": the bill's number, not a line
        ref = REF.search(rest)
        lines.append({"date": when, "description": rest[:200], "amount": value, "reference": ref.group(1) if ref else ""})
    return lines, total


def number(text):
    """The bill's number when the text says it (e.g. "Fatura nr 2026/14"), else ""."""
    m = NUMBER.search(text)
    return m.group(1) if m and any(ch.isdigit() for ch in m.group(1)) else ""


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


def _pool(currency):
    """The costs a line may be linked to: the clinic's (a patient paying the supplier directly is not), not
    cancelled or archived, in this currency, on no other bill."""
    return [*Expense.objects.filter(currency=currency, paid_by=Expense.PaidBy.CLINIC, invoice__isnull=True)
            .exclude(status=Expense.Status.CANCELLED).select_related("person"),
            *ClinicCost.objects.filter(currency=currency, invoice__isnull=True).exclude(status=Expense.Status.CANCELLED)]


def target(cost):
    return f"{'expense' if isinstance(cost, Expense) else 'cost'}:{cost.pk}"


def candidates(row, supplier, currency):
    """(costs this line may be, the choice to suggest, a warning). The same reference first (its amount must agree);
    else the same supplier and amount. One clear match is suggested; none suggests a new cost; several, or a
    reference with another amount, suggest nothing: a person decides."""
    key = SupplierInvoice.key(supplier)
    pool = [c for c in _pool(currency) if not key or SupplierInvoice.key(c.supplier) in (key, "")]
    ref = (row.get("reference") or "").strip().lower()
    by_ref = [c for c in pool if ref and c.reference.strip().lower() == ref]
    if by_ref:
        if len(by_ref) == 1 and by_ref[0].amount == row["amount"]:
            return by_ref, target(by_ref[0]), ""
        return by_ref, "", _("The same reference has another amount: check it.")
    same = [c for c in pool if c.amount == row["amount"]]
    if len(same) > 1:
        return same, "", _("Several costs could be this line: choose one.")
    if ref and same and same[0].reference.strip():  # same amount, another job: never suggested
        return same, "", _("A cost with this amount has another reference: check it.")
    return same, target(same[0]) if same else "new", ""


def confirm(head, rows, pdf_path, user=None):
    """Save the checked bill once. head: supplier, number, date, currency, total (or None), kind, accept (the
    difference between the lines and the total was checked). rows: date, description, reference, amount, choice
    ("expense:<pk>", "cost:<pk>", "new" or "skip"). Returns (invoice, created): a bill already confirmed (the same
    supplier and number, also by two people at once) returns it again and saves nothing new."""
    supplier, num, currency = " ".join(head["supplier"].split()), head["number"].strip(), head["currency"]
    if not supplier or not num:
        raise ValidationError(_("Write the supplier and the bill's number."))
    rows = [r for r in rows if r.get("amount")]
    if not rows:
        raise ValidationError(_("No line with an amount: type the bill's lines. Nothing was saved."))
    for n, r in enumerate(rows, 1):
        if not r.get("choice"):
            raise ValidationError(_("Line %(n)s: choose an existing cost, a new cost, or leave it out.") % {"n": n})
    if all(r["choice"] == "skip" for r in rows):
        raise ValidationError(_("Every line is left out: a bill needs at least one cost. Nothing was saved."))
    counted = sum((r["amount"] for r in rows if r["choice"] != "skip"), Decimal("0"))
    if head.get("total") is not None and counted != head["total"] and not head.get("accept"):
        raise ValidationError(_("The lines add up to %(lines)s, the bill says %(total)s. Check them, or tick that the "
                                "difference was checked. Nothing was saved.") % {"lines": counted, "total": head["total"]})
    with transaction.atomic():
        invoice = SupplierInvoice(supplier=supplier, supplier_key=SupplierInvoice.key(supplier), number=num,
                                  date=head["date"], currency=currency, total=head.get("total"), confirmed_by=user)
        invoice.document.name = pdf_path or ""
        try:
            with transaction.atomic():
                invoice.save()  # a second confirmation waits here for the first, then finds it
        except IntegrityError:
            done = SupplierInvoice.objects.get(supplier_key=invoice.supplier_key, number=num)
            if not _same_bill(done, invoice, rows):
                raise ValidationError(_("Bill %(bill)s was already confirmed with other lines or amounts. Check the "
                                        "number and the lines. Nothing was saved.") % {"bill": done})
            return done, False  # the same bill again (a retry, or two people at once): nothing new
        chosen = set()
        for n, r in enumerate(rows, 1):
            if r["choice"] == "skip":
                continue
            if r["choice"] == "new":
                cost = ClinicCost(date=r.get("date") or invoice.date, kind=head.get("kind") or _("Dental lab"),
                                  description=r.get("description", "")[:200], supplier=supplier,
                                  reference=r.get("reference", "")[:60], amount=r["amount"], currency=currency,
                                  status=Expense.Status.PLANNED, invoice=invoice)  # not paid yet: no cash moves
                cost.document.name = pdf_path or ""
                cost.save()
                continue
            kind, _sep, pk = r["choice"].partition(":")
            model = {"expense": Expense, "cost": ClinicCost}.get(kind)
            cost = model.objects.select_for_update().filter(pk=pk).first() if model and pk.isdigit() else None
            if cost is None or r["choice"] in chosen or cost.currency != currency or cost.status == Expense.Status.CANCELLED \
                    or (isinstance(cost, Expense) and cost.paid_by != Expense.PaidBy.CLINIC):
                raise ValidationError(_("Line %(n)s: that cost cannot be linked. Nothing was saved.") % {"n": n})
            if cost.invoice_id:
                raise ValidationError(_("Line %(n)s: that cost is already on bill %(bill)s. Nothing was saved.")
                                      % {"n": n, "bill": cost.invoice})
            if SupplierInvoice.key(cost.supplier) not in (invoice.supplier_key, "") or (
                    r.get("reference") and cost.reference.strip() and cost.reference.strip().lower()
                    != r["reference"].strip().lower()):
                raise ValidationError(_("Line %(n)s: that cost is from another supplier or job. Nothing was saved.")
                                      % {"n": n})
            if cost.amount != r["amount"]:
                raise ValidationError(_("Line %(n)s says %(line)s but the cost is %(cost)s: correct one of them first. "
                                        "Nothing was saved.") % {"n": n, "line": r["amount"], "cost": cost.amount})
            chosen.add(r["choice"])
            cost.invoice = invoice
            cost.save()  # only the link: amount, status, method and day paid stay as they were
    return invoice, True


def _same_bill(done, again, rows):
    """L1 review: a retry is the same bill (date, currency, total, the amounts of its lines); anything else that reuses
    the supplier and number is a conflict, never the earlier bill returned as if saved."""
    lines = sorted(c.amount for c in [*done.expenses.all(), *done.costs.all()])
    return ((done.date, done.currency, done.total) == (again.date, again.currency, again.total)
            and lines == sorted(r["amount"] for r in rows if r["choice"] != "skip"))
