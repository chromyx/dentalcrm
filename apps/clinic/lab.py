"""1.5 Lab mailbox (docs/PLAN_LAB_EMAIL.md, pieces 1–2): read the lab's e-mails and file their scans on the patient.

The subject names the patient ("Name Surname", optionally a phone). One clear match → that file; none → a new file
marked "from the lab, check the details"; two or more → no guess: filed nowhere, listed on Klinika to pick by hand.
Attachments go to Documents → X-rays and scans byte for byte; links (WeTransfer, portals) are saved as links.

L1: a supplier's bill is told apart first, before any patient lookup (finance.bill_intake): it never opens a file,
becomes a scan or charges a patient; it is saved by itself only from the configured, verified supplier source."""

import email
import hashlib
import imaplib
import re
from email.header import decode_header, make_header
from email.utils import parseaddr

from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.audit import recorder

from .models import LabMailbox, LabMessage

LINK = re.compile(r"https?://[^\s<>\"']+")


def _text(value):
    return str(make_header(decode_header(value or ""))).strip()


def find_patient(subject):
    """(person or None, several) for the name (and phone) in the subject."""
    from apps.people.models import Person
    from apps.people.services import normalize_phone

    phone = normalize_phone(" ".join(re.findall(r"[+\d][\d ]{7,}", subject))) if re.search(r"\d{6}", subject) else ""
    words = [w for w in re.findall(r"[^\W\d_]+", subject) if len(w) > 1 and w.lower() not in {"re", "fw", "fwd", "scan", "ceph"}]
    people = Person.objects.filter(merged_into__isnull=True)
    if phone:
        by_phone = list(people.filter(Q(phone=phone) | Q(phone_alt=phone))[:2])
        if len(by_phone) == 1:
            return by_phone[0], False
    if len(words) < 2:
        return None, False
    match = Q()
    for first, last in ((words[0], words[-1]), (words[-1], words[0])):
        match |= Q(first_name__iexact=first, last_name__iexact=last)
    found = list(people.filter(match)[:2])
    return (found[0], False) if len(found) == 1 else (None, len(found) > 1)


def verified(msg):
    """A "From" line can be faked: trust it only when the mail server checked the sender (Gmail writes
    "Authentication-Results: ... dkim=pass / spf=pass ... dmarc=pass")."""
    results = " ".join(msg.get_all("Authentication-Results") or []).lower()
    return "dmarc=pass" in results or ("dkim=pass" in results and "spf=pass" in results)


@transaction.atomic
def file_message(raw):
    """Handle one e-mail (bytes). Returns the LabMessage (a scan), the BillIntake (a bill), or None when it was
    handled before or is not from the lab."""
    from apps.documents.models import Document
    from apps.documents.services import store, store_link
    from apps.finance import bill_intake
    from apps.finance.models import BillIntake
    from apps.people.models import Person
    from apps.people.services import make_patient

    msg = email.message_from_bytes(raw)
    message_id = (msg.get("Message-ID") or "").strip()[:300]
    if message_id and LabMessage.objects.filter(message_id=message_id).exists():
        return None
    box, sender = LabMailbox.get(), parseaddr(msg.get("From", ""))[1]
    subject = _text(msg.get("Subject"))[:300]
    if not message_id:  # L1 delivery review: a bill without a Message-ID is kept once (by its bytes), never lost
        if not (box.bill_sender(sender) or (box.allowed(sender) and verified(msg) and bill_intake.is_bill(msg, subject))):
            return None  # a scan without a Message-ID: as before
        return bill_intake.receive(raw, msg, bill_intake.NO_ID + hashlib.sha256(raw).hexdigest(), sender, subject)
    # before any patient lookup: everything from a bill address (even unreadable, even unchecked: it waits for a
    # person), and anything that looks like a bill from the lab, goes to the bills, never to a scan or a patient
    if box.bill_sender(sender) or BillIntake.objects.filter(message_id=message_id).exists() \
            or (box.allowed(sender) and verified(msg) and bill_intake.is_bill(msg, subject)):
        return bill_intake.receive(raw, msg, message_id, sender, subject)
    if not box.allowed(sender) or not verified(msg):
        return None
    person, several = find_patient(subject)
    new_file = False
    if person is None and not several:
        words = [w for w in re.findall(r"[^\W\d_]+", subject) if len(w) > 1]
        if len(words) >= 2:
            person = Person.objects.create(first_name=words[0].title(), last_name=" ".join(words[1:]).title()[:80])
            make_patient(person)
            new_file = True
    record = LabMessage.objects.create(message_id=message_id, subject=subject, person=person, new_file=new_file)
    if person is None:
        return record
    note = "From the lab" + (": check the details" if new_file else "")
    for part in msg.walk():
        name = part.get_filename()
        if name and not part.is_multipart():
            try:
                store(person, SimpleUploadedFile(_text(name), part.get_payload(decode=True) or b""), Document.Folder.XRAY,
                      notes=note[:250])
            except ValidationError:  # shortcut: only photos and PDFs are kept; 3D files (STL, DICOM) need a viewer first
                record.skipped = ", ".join(filter(None, [record.skipped, _text(name)]))[:300]
            else:
                record.files += 1
        elif part.get_content_type() in ("text/plain", "text/html") and not name:
            body = part.get_payload(decode=True) or b""
            for url in dict.fromkeys(LINK.findall(body.decode(part.get_content_charset() or "utf-8", "replace"))):
                store_link(person, url.rstrip(".,)"), Document.Folder.XRAY, title=subject[:100], notes=note[:250])
                record.links += 1
    record.save()
    return record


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
