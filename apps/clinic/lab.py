"""1.5 Lab mailbox (docs/PLAN_LAB_EMAIL.md) → L1 bills and L2 scans: read the lab's e-mails, one transaction each.

L1: a supplier's bill is told apart first, before anything else (finance.bill_intake): it never becomes a scan or a
patient, and is saved by itself only from the configured, verified supplier source.
L2: a scan is filed only by the exact order code of this clinic from the verified scan address (apps/clinic/scans.py),
never by a name or a phone number in the subject; anything else waits for a person. No patient is ever created here.
Older e-mails stay as LabMessage rows (history)."""

import email
import hashlib
import imaplib
from email.header import decode_header, make_header
from email.utils import parseaddr

from django.db import transaction
from django.utils import timezone

from apps.audit import recorder

from .models import LabMailbox, LabMessage


def _text(value):
    return str(make_header(decode_header(value or ""))).strip()


def verified(msg):
    """A "From" line can be faked: trust it only when the mail server checked the sender (Gmail writes
    "Authentication-Results: ... dkim=pass / spf=pass ... dmarc=pass")."""
    results = " ".join(msg.get_all("Authentication-Results") or []).lower()
    return "dmarc=pass" in results or ("dkim=pass" in results and "spf=pass" in results)


@transaction.atomic
def file_message(raw):
    """Handle one e-mail (bytes). Returns the BillIntake (a bill), the ScanIntake (a scan), or None when it was
    handled before or is not from the lab."""
    from apps.finance import bill_intake
    from apps.finance.models import BillIntake

    from . import scans
    from .models import ScanIntake

    msg = email.message_from_bytes(raw)
    message_id = (msg.get("Message-ID") or "").strip()[:300]
    if message_id and LabMessage.objects.filter(message_id=message_id).exists():
        return None  # handled before L2 (history)
    box, sender = LabMailbox.get(), parseaddr(msg.get("From", ""))[1]
    subject = _text(msg.get("Subject"))[:300]
    identity = message_id or bill_intake.NO_ID + hashlib.sha256(raw).hexdigest()  # kept once by its bytes, never lost
    # bills first: everything from a bill address (even unreadable, even unchecked: it waits for a person), anything
    # that looks like a bill from the lab, and any Message-ID a bill already used, never becomes a scan
    if box.bill_sender(sender) or BillIntake.objects.filter(message_id=identity).exists() \
            or (box.allowed(sender) and verified(msg) and bill_intake.is_bill(msg, subject)):
        return bill_intake.receive(raw, msg, identity, sender, subject)
    if box.allowed(sender) or ScanIntake.objects.filter(message_id=identity).exists():
        return scans.receive(raw, msg, identity, sender, subject)  # verified there; held when not
    return None


def read_mailbox():
    """The 5-minute job: read new mail from the lab. Safe to run twice (each Message-ID once)."""
    box = LabMailbox.get()
    if not box.ready:
        return 0
    handled = 0
    try:
        with imaplib.IMAP4_SSL(box.host) as imap:
            imap.login(box.username, box.password)
            imap.select("INBOX")
            _status, data = imap.search(None, "UNSEEN")
            box.last_error = ""
            for num in data[0].split():
                _status, parts = imap.fetch(num, "(BODY.PEEK[])")  # read without marking it read
                try:
                    with recorder.system():
                        if file_message(parts[0][1]):
                            handled += 1
                except Exception as exc:  # noqa: BLE001 - nothing was saved (one transaction): it stays unread, tried again
                    box.last_error = f"{type(exc).__name__}: {exc}"[:300]
                    continue
                imap.store(num, "+FLAGS", "\\Seen")  # only once handled (or known), so an interruption loses nothing
    except (imaplib.IMAP4.error, OSError) as exc:
        box.last_error = str(exc)[:300]
    box.last_checked = timezone.now()
    with recorder.system():
        box.save()
    return handled
