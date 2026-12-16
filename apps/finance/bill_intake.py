"""L1 · lab bills by e-mail → Finances, with nobody retyping (Kartela_lab_automation.md, ROADMAP_pilot_gates.md).

The lab mailbox (apps/clinic/lab.py) routes every e-mail from a bill address, and every e-mail that looks like a
bill, here first, before any patient lookup: a bill never becomes a scan, a patient or a patient's charge. A bill is
saved by itself only when everything is exact (L1 review, Lab_invoice_Codex_review.md):
- the source: the top Authentication-Results line is the configured receiving server's own, with dmarc=pass for the
  sender's domain (header.from), and the sender is one of Settings → Lab mailbox → bill addresses;
- one PDF in the one supported layout (SUPPORTED below): the supplier on the first line exactly as configured, this
  clinic's NIPT exactly on the "Klienti:" line, one number, one date, one currency (EUR or ALL), one total equal to
  its lines, every line "dd.mm.yyyy description REF amount" with one reference and a positive amount, nothing else;
- each line, under the supplier's lock (two bills never both take a job as new): its reference on exactly one open
  clinic cost of that same supplier with the same amount and currency (linked), or on no cost at all and no
  unreferenced cost that could be it (a new cost, not paid yet).
Then lab_bill.confirm saves it once. Whatever is uncertain waits in Finances → Lab bills received with the reason,
the original kept privately and nothing else written. The same e-mail again is ignored; the same Message-ID with
other attachment contents waits. Only a recorded payment (lab_bill.pay) moves money."""

import email
import hashlib
import re
from datetime import date
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.core.storage import private_storage

from . import lab_bill
from .models import BillIntake, ClinicCost, Expense, SupplierInvoice, lock_message, lock_supplier

WORDS = re.compile(r"fatur|invoice|factur|rechnung", re.I)
NO_ID = "no-message-id:"  # + sha256 of the e-mail's bytes, for a bill e-mail that came without a Message-ID
# The one supported layout (synthetic until the clinic's lab sends a real bill; shortcut: one layout, add another
# here when a second lab joins):
#   <supplier>
#   Klienti: <clinic> NIPT <tax id>
#   Fatura nr <number>
#   Data dd.mm.yyyy
#   Monedha EUR|ALL
#   dd.mm.yyyy <description> <REF> <amount>      (one or more)
#   Totali <amount>
NUM = r"(?:\d{1,3}(?:\.\d{3})+|\d+)(?:,\d{2})?"
DAY = r"\d{2}\.\d{2}\.\d{4}"
REF = r"[A-Z]{1,5}-\d{2,8}"
FIELDS = {"client": re.compile(r"^Klienti:\s*(.+?)\s+NIPT\s+(\S+)$", re.I),
          "number": re.compile(r"^Fatura nr\s+(\S+)$", re.I),
          "date": re.compile(rf"^Data\s+({DAY})$", re.I),
          "currency": re.compile(r"^Monedha\s+(.+)$", re.I),
          "total": re.compile(rf"^Totali\s+({NUM})$", re.I)}
ITEM = re.compile(rf"^({DAY})\s+(.+?)\s+({REF})\s+({NUM})$")
ANY_REF = re.compile(rf"\b{REF}\b")
LOOSE_ITEM = re.compile(rf"^{DAY}\s+.+\s+{NUM}$")


def _pdfs(msg):
    return [part.get_payload(decode=True) or b"" for part in msg.walk()
            if not part.is_multipart() and part.get_filename()
            and (part.get_content_type() == "application/pdf" or part.get_filename().lower().endswith(".pdf"))]


def is_bill(msg, subject):
    """A supplier's bill, by its subject or file name, or a PDF that reads as a bill (a number and a total). Asked
    before anything looks for a patient (the bill addresses' mail comes here whatever it looks like)."""
    names = " ".join(filter(None, (p.get_filename() for p in msg.walk() if not p.is_multipart())))
    if WORDS.search(subject) or WORDS.search(names):
        return True
    for data in _pdfs(msg):
        text = lab_bill.read_pdf(data)
        if lab_bill.number(text) and lab_bill.TOTAL.search(text):
            return True
    return False


def content_hash(msg):
    """What the attachments say: each PDF's text (else its bytes), and any other file's bytes, in order. A re-sent
    e-mail has the same; a changed bill under the same Message-ID does not."""
    digest = hashlib.sha256()
    for part in msg.walk():
        if part.is_multipart() or not part.get_filename():
            continue
        data = part.get_payload(decode=True) or b""
        text = lab_bill.read_pdf(data) if data.startswith(b"%PDF-") else ""
        digest.update(b"\0" + (" ".join(text.split()).encode() if text.strip() else data))
    return digest.hexdigest()


def aligned(msg, box, sender):
    """True when the receiving server (the top Authentication-Results line, the one it added itself: lower ones can be
    written by anyone) is the configured one and says dmarc=pass for the sender's own domain."""
    results = msg.get_all("Authentication-Results") or []
    if not results or not box.trusted_receiver.strip():
        return False
    top = " ".join(str(results[0]).split())
    server = top.split(";", 1)[0].split()[0].lower() if top.split(";", 1)[0].strip() else ""
    domain = sender.rpartition("@")[2].lower()
    passed = {d.lower().strip(".") for d in re.findall(r"\bdmarc=pass\b[^;]*?\bheader\.from=([^\s;]+)", top, re.I)}
    return server == box.trusted_receiver.strip().lower() and bool(domain) and domain in passed


def _keep(folder, data, suffix):
    path = f"{folder}/{hashlib.sha256(data).hexdigest()}{suffix}"
    if not private_storage().exists(path):
        private_storage().save(path, ContentFile(data))
    return path


def receive(raw, msg, message_id, sender, subject):
    """One bill e-mail (inside the mailbox's transaction): claimed once by its Message-ID and attachment contents,
    kept privately, then read. Returns the BillIntake, or None when this very e-mail was already handled (also by
    another worker at the same time). The same Message-ID with other contents is kept and waits ("resent")."""
    digest = content_hash(msg)
    lock_message(message_id)  # the same Message-ID one delivery at a time, then look for an earlier one
    if BillIntake.objects.filter(message_id=message_id, content_hash=digest).exists():
        return None
    earlier = BillIntake.objects.filter(message_id=message_id).exists()
    try:
        with transaction.atomic():
            intake = BillIntake.objects.create(message_id=message_id, content_hash=digest, sender=sender[:200],
                                               subject=subject[:300])
    except IntegrityError:
        return None
    intake.original.name = _keep("lab-mail", raw, ".eml")
    from apps.clinic.scans import mentions

    intake.mentions = mentions(msg, subject)
    pdfs = _pdfs(msg)
    if len(pdfs) == 1 and pdfs[0].startswith(b"%PDF-"):
        intake.document.name = lab_bill.keep_pdf(pdfs[0])
    if earlier:  # never saved by itself: a person compares it with the first one
        return _hold(intake, "resent", message_id)
    if message_id.startswith(NO_ID):  # no Message-ID: kept once (by its exact bytes), a person checks it
        return _hold(intake, "noid")
    process(intake)
    return intake


def _hold(intake, reason, detail=""):
    intake.status, intake.reason, intake.detail = BillIntake.Status.REVIEW, reason, str(detail)[:300]
    intake.save()
    return intake


def _amount(text):
    return Decimal(text.replace(".", "").replace(",", "."))


def _day(text):
    d, m, y = (int(x) for x in text.split("."))
    return date(y, m, d)


def read(text, supplier, tax_id):
    """(head, lines, reason, detail): the bill in the supported layout, or why it is not certain enough to save."""
    rows = [" ".join(line.split()) for line in text.splitlines() if line.strip()]
    if not rows or rows[0].lower() != " ".join(supplier.split()).lower():
        return None, None, "supplier", rows[0][:100] if rows else ""
    found, lines = {k: [] for k in FIELDS}, []
    for row in rows[1:]:
        field = next(((k, m) for k, rx in FIELDS.items() if (m := rx.match(row))), None)
        if field:
            found[field[0]].append(field[1])
            continue
        if m := ITEM.match(row):
            if ANY_REF.search(m.group(2)):
                return None, None, "reference", row[:100]  # two references on one line
            try:
                when = _day(m.group(1))
            except ValueError:
                return None, None, "line", row[:100]
            lines.append({"date": when, "description": m.group(2)[:200], "reference": m.group(3),
                          "amount": _amount(m.group(4))})
        elif LOOSE_ITEM.match(row) and not ANY_REF.search(row):
            return None, None, "reference", row[:100]
        else:
            return None, None, "line", row[:100]  # a negative amount, a partial line, anything else
    if len(found["client"]) != 1 or not tax_id.strip() or found["client"][0].group(2).lower() != tax_id.strip().lower():
        return None, None, "clinic", ""
    if any(len(found[k]) != 1 for k in ("number", "date", "total")) or not lines:
        return None, None, "fields", ""
    currency = found["currency"][0].group(1).strip().upper() if len(found["currency"]) == 1 else ""
    if currency not in ("EUR", "ALL"):
        return None, None, "currency", currency[:20]
    try:
        day = _day(found["date"][0].group(1))
    except ValueError:
        return None, None, "fields", ""
    total = _amount(found["total"][0].group(1))
    head = {"supplier": " ".join(supplier.split()), "number": found["number"][0].group(1), "date": day,
            "currency": currency, "total": total, "kind": "Laborator"}
    counted = sum((r["amount"] for r in lines), Decimal("0"))
    if counted != total:
        return head, lines, "total", f"{counted} ≠ {total}"
    refs = [r["reference"].lower() for r in lines]
    if len(set(refs)) != len(refs):
        return head, lines, "match", ", ".join(sorted({x for x in refs if refs.count(x) > 1}))
    return head, lines, "", ""


def _choice(row, head):
    """The automatic choice for one line, or ("", reason) when a person must decide. Never by name or amount alone,
    never a cost whose supplier is another or not recorded (no evidence it is this lab's job)."""
    key, ref = SupplierInvoice.key(head["supplier"]), row["reference"].strip()
    same_ref = [c for model in (Expense, ClinicCost)
                for c in model.objects.filter(reference__iexact=ref).exclude(status=Expense.Status.CANCELLED)]
    if any(SupplierInvoice.key(c.supplier) != key for c in same_ref):
        return "", "match"
    if any(c.invoice_id for c in same_ref):
        return "", "billed"
    if not same_ref:
        loose = [c for c in lab_bill._pool(head["currency"]) if c.amount == row["amount"] and not c.reference.strip()
                 and SupplierInvoice.key(c.supplier) in (key, "")]
        return ("new", "") if not loose else ("", "match")  # a job recorded without its reference: a person links it
    cost = same_ref[0]
    clinic_paid = not isinstance(cost, Expense) or cost.paid_by == Expense.PaidBy.CLINIC  # never a patient's own payment
    if len(same_ref) == 1 and clinic_paid and (cost.amount, cost.currency) == (row["amount"], head["currency"]):
        return lab_bill.target(cost), ""
    return "", "match"


def _data(head, lines):
    out = {k: (str(v) if v is not None else "") for k, v in (head or {}).items()}
    out["lines"] = [{"date": str(r["date"] or ""), "description": r["description"], "reference": r["reference"],
                     "amount": str(r["amount"])} for r in (lines or [])]
    return out


def process(intake, user=None):
    """Read the kept bill and save it when everything is exact; else hold it with the reason. Safe to run again."""
    from apps.clinic.models import LabMailbox
    from apps.core.models import ClinicSettings

    box = LabMailbox.get()
    with private_storage().open(intake.original.name, "rb") as fh:
        msg = email.message_from_bytes(fh.read())
    if not (box.bills_ready and box.bill_sender(intake.sender) and aligned(msg, box, intake.sender)):
        return _hold(intake, "source", intake.sender)
    if not intake.document.name:
        return _hold(intake, "pdf")
    with private_storage().open(intake.document.name, "rb") as fh:
        text = lab_bill.read_pdf(fh.read())
    head, lines, reason, detail = read(text, box.bill_supplier, ClinicSettings.get().tax_id)
    intake.data = _data(head, lines)
    if reason:
        return _hold(intake, reason, detail)
    lock_supplier(SupplierInvoice.key(head["supplier"]))  # match and save under one lock; read again after waiting
    done = SupplierInvoice.objects.filter(supplier_key=SupplierInvoice.key(head["supplier"]), number=head["number"]).first()
    rows = []
    for r in lines:
        if done is None:
            choice, why = _choice(r, head)
            if why:
                return _hold(intake, why, r["reference"])
        else:
            choice = "new"  # only compared with the bill already saved, never written
        rows.append({**r, "choice": choice})
    if done is not None and done.content_key != lab_bill.content_key(head, rows):
        return _hold(intake, "changed", head["number"])
    try:
        with transaction.atomic():
            invoice, created = lab_bill.confirm(head, rows, intake.document.name, user)
    except ValidationError as exc:
        return _hold(intake, "conflict", " ".join(exc.messages))
    intake.invoice, intake.reason, intake.detail = invoice, "", ""
    intake.status = BillIntake.Status.SAVED if created else BillIntake.Status.DUPLICATE
    intake.resolved_at, intake.resolved_by = timezone.now(), user
    intake.save()
    return intake


@transaction.atomic
def retry(intake, user):
    """Finances → Lab bills received → Try again (after the costs or the settings were put right). A bill held as
    "resent" (the same Message-ID with other contents) or "noid" (no Message-ID) is never saved by itself: open it in
    the bill check."""
    intake = BillIntake.objects.select_for_update().get(pk=intake.pk)
    if intake.status != BillIntake.Status.REVIEW or intake.reason in ("resent", "noid"):
        return intake
    return process(intake, user)


@transaction.atomic
def dismiss(intake, user):
    """Set aside (not a bill, or imported by hand): kept, never deleted, recorded in the history."""
    intake = BillIntake.objects.select_for_update().get(pk=intake.pk)
    if intake.status == BillIntake.Status.REVIEW:
        intake.status, intake.resolved_at, intake.resolved_by = BillIntake.Status.DISMISSED, timezone.now(), user
        intake.save()
    return intake
