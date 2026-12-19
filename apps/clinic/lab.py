"""1.5 Lab mailbox (docs/PLAN_LAB_EMAIL.md) → L1 bills and L2 scans: read the lab's e-mails, one transaction each.

L1: a supplier's bill is told apart first, before anything else (finance.bill_intake): it never becomes a scan or a
patient, and is saved by itself only from the configured, verified supplier source.
L2: a scan is filed only by the exact order code of this clinic from the verified scan address (apps/clinic/scans.py),
never by a name or a phone number in the subject; anything else waits for a person. No patient is ever created here.
Older e-mails stay as LabMessage rows (history)."""

import email
import hashlib
import imaplib
from datetime import timedelta
from email.header import decode_header, make_header
from email.utils import parseaddr

from django.db import transaction
from django.utils import timezone

from apps.audit import recorder

from .models import LabMailbox, LabMessage, MailTrouble


def _text(value):
    return str(make_header(decode_header(value or ""))).strip()


def verified(msg):
    """A "From" line can be faked: trust it only when the mail server checked the sender (Gmail writes
    "Authentication-Results: ... dkim=pass / spf=pass ... dmarc=pass")."""
    results = " ".join(msg.get_all("Authentication-Results") or []).lower()
    return "dmarc=pass" in results or ("dkim=pass" in results and "spf=pass" in results)


NOT_SENT = "The mail server did not send an e-mail it listed."


def identity_of(msg, raw):
    """Its Message-ID, or the hash of its bytes: kept once, never lost."""
    from apps.finance import bill_intake

    return (msg.get("Message-ID") or "").strip()[:300] or bill_intake.NO_ID + hashlib.sha256(raw).hexdigest()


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
    identity = identity_of(msg, raw)
    # bills first: everything from a bill address (even unreadable, even unchecked: it waits for a person), anything
    # that looks like a bill from the lab, and any Message-ID a bill already used, never becomes a scan
    if box.bill_sender(sender) or BillIntake.objects.filter(message_id=identity).exists() \
            or (box.allowed(sender) and verified(msg) and bill_intake.is_bill(msg, subject)):
        return bill_intake.receive(raw, msg, identity, sender, subject)
    if box.allowed(sender) or ScanIntake.objects.filter(message_id=identity).exists():
        return scans.receive(raw, msg, identity, sender, subject)  # verified there; held when not
    return None


@transaction.atomic
def _trouble(raw, exc):
    """ID7: keep who it is from and how often it failed, for Klinika → To check (never the e-mail itself)."""
    msg = email.message_from_bytes(raw)
    try:
        subject = _text(msg.get("Subject"))[:300]
    except Exception:  # noqa: BLE001 - the subject itself may be what cannot be read
        subject = ""
    try:
        from .scans import mentions

        named = mentions(msg, subject)
    except Exception:  # noqa: BLE001 - not known whose it is: only the Owner sees it while there are Owner-only orders
        named = None
    row, created = MailTrouble.objects.select_for_update().get_or_create(
        identity=identity_of(msg, raw), defaults={"sender": parseaddr(msg.get("From", ""))[1][:200], "subject": subject,
                                                  "mentions": named, "error": type(exc).__name__[:100]})
    if not created:
        row.tries, row.error = row.tries + 1, type(exc).__name__[:100]
        row.save()


def _handle(raw):
    """One e-mail of the mailbox: True when something was received. One a person closed is not tried again."""
    row = MailTrouble.objects.filter(identity=identity_of(email.message_from_bytes(raw), raw)).first()
    if row and row.closed_by_id:
        return False
    done = file_message(raw)
    if row and row.closed_at is None:
        row.closed_at = timezone.now()
        row.save()
    return bool(done)


SINCE_DAYS = 14
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


def _imap_date(day):
    return f"{day.day}-{MONTHS[day.month - 1]}-{day.year}"  # IMAP's own form, whatever the server's language


def _known(header):
    """An e-mail already handled (or closed by a person), by its Message-ID; one without it is read again."""
    from apps.finance.models import BillIntake

    from .models import ScanIntake

    message_id = (email.message_from_bytes(header).get("Message-ID") or "").strip()[:300]
    if not message_id:
        return False
    return (LabMessage.objects.filter(message_id=message_id).exists()
            or ScanIntake.objects.filter(message_id=message_id).exists()
            or BillIntake.objects.filter(message_id=message_id).exists()
            or MailTrouble.objects.filter(identity=message_id, closed_by__isnull=False).exists())


def read_mailbox():
    """The 5-minute job: read new mail from the lab. Safe to run twice (each Message-ID once)."""
    from apps.core import modules

    box = LabMailbox.get()
    if not box.ready or not modules.on("lab_mail"):  # A3: the clinic's switch, checked when the job runs
        return 0
    handled = 0
    try:
        with imaplib.IMAP4_SSL(box.host, timeout=60) as imap:  # a silent server never holds the worker
            imap.login(box.username, box.password)
            imap.select("INBOX")
            # only the lab's mail (anything else stays as it is), opened in Gmail or not: someone reading the
            # mailbox must never hide a scan. The last 14 days; each e-mail is handled once (its Message-ID).
            who = [a.strip() for a in f"{box.senders},{box.bill_senders}".split(",") if a.strip()]
            status, data = imap.search(None, "SINCE", _imap_date(timezone.localdate() - timedelta(days=SINCE_DAYS)),
                                       *["OR"] * (len(who) - 1), *[x for a in who for x in ("FROM", f'"{a}"')])
            if status != "OK" or not data or not isinstance(data[0], bytes):
                raise imaplib.IMAP4.error("The mailbox did not return the unread list.")
            box.last_error, missing = "", False
            for num in data[0].split():
                status, head = imap.fetch(num, "(BODY.PEEK[HEADER.FIELDS (MESSAGE-ID)])")
                if status == "OK" and head and isinstance(head[0], tuple) and _known(head[0][1]):
                    continue  # handled before: not downloaded again
                status, parts = imap.fetch(num, "(BODY.PEEK[])")  # read without marking it read
                if status != "OK" or not parts or not isinstance(parts[0], tuple) or not parts[0][1]:  # nothing: next time
                    missing = True
                    continue
                with recorder.system():
                    try:
                        handled += _handle(parts[0][1])
                    except Exception as exc:  # noqa: BLE001 - nothing was saved (one transaction): it stays unread, tried again
                        box.last_error = f"{type(exc).__name__}: {exc}"[:300]
                        _trouble(parts[0][1], exc)
                        continue
                imap.store(num, "+FLAGS", "\\Seen")  # only once handled (or known), so an interruption loses nothing
        if missing:
            box.last_error = NOT_SENT
        box.failing_since = (box.failing_since or timezone.now()) if missing else None  # until a check gets them all
    except (imaplib.IMAP4.error, OSError) as exc:
        box.last_error = str(exc)[:300]
        box.failing_since = box.failing_since or timezone.now()
    box.last_checked = timezone.now()
    with recorder.system():
        box.save()
    return handled
