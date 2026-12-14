"""1.5 Lab mailbox (docs/PLAN_LAB_EMAIL.md, pieces 1–2): read the lab's e-mails and file their scans on the patient.

The subject names the patient ("Name Surname", optionally a phone). One clear match → that file; none → a new file
marked "from the lab, check the details"; two or more → no guess: filed nowhere, listed on Klinika to pick by hand.
Attachments go to Documents → X-rays and scans byte for byte; links (WeTransfer, portals) are saved as links."""

import email
import imaplib
import re
from email.header import decode_header, make_header
from email.utils import parseaddr

from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.audit import recorder
from apps.core.storage import private_storage

from .models import LabMailbox, LabMessage

LINK = re.compile(r"https?://[^\s<>\"']+")


def _text(value):
    return str(make_header(decode_header(value or ""))).strip()


def find_patient(subject):
    """(person or None, several) for the name (and phone) in the subject."""
    from apps.people.models import Person
    from apps.people.services import normalize_phone

    try:  # a number that is no phone (an order number) must not stop the e-mail from being filed
        phone = normalize_phone(" ".join(re.findall(r"[+\d][\d ]{7,}", subject))) if re.search(r"\d{6}", subject) else ""
    except ValidationError:
        phone = ""
    words = [w for w in re.findall(r"[^\W\d_]+", subject) if len(w) > 1 and w.lower() not in {"re", "fw", "fwd", "scan", "ceph"}]
    people = Person.objects.filter(merged_into__isnull=True)
    if phone:
        by_phone = list(people.filter(Q(phone=phone) | Q(phone_alt=phone))[:2])
        if len(by_phone) == 1:
            one, text = by_phone[0], subject.lower()
            if len(words) < 2 or (one.first_name.lower() in text and one.last_name.lower() in text):
                return one, False
            return None, True  # the phone says one patient, the name another: never guessed (A5)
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
    """Handle one e-mail (bytes). Returns the LabMessage, or None when it was handled before or is not from the lab."""
    from apps.people.models import Person
    from apps.people.services import make_patient

    msg = email.message_from_bytes(raw)
    message_id = (msg.get("Message-ID") or "").strip()[:300]
    if not message_id or LabMessage.objects.filter(message_id=message_id).exists():
        return None
    if not LabMailbox.get().allowed(parseaddr(msg.get("From", ""))[1]) or not verified(msg):
        return None
    subject = _text(msg.get("Subject"))[:300]
    person, several = find_patient(subject)
    new_file = False
    if person is None and not several:
        words = [w for w in re.findall(r"[^\W\d_]+", subject) if len(w) > 1]
        if len(words) >= 2:
            person = Person.objects.create(first_name=words[0].title(), last_name=" ".join(words[1:]).title()[:80])
            make_patient(person)
            new_file = True
    record = LabMessage.objects.create(message_id=message_id, subject=subject, person=person, new_file=new_file)
    if person is None:  # kept whole until a person picks the patient (Klinika → the lab row → File it), never lost (A5)
        private_storage().save(held_path(record), ContentFile(raw))
        return record
    _file_parts(record, msg, person, "From the lab" + (": check the details" if new_file else ""))
    return record


def held_path(record):
    return f"lab-mail/{record.pk}.eml"


def held(record):
    """True while the e-mail waits for a person to pick its patient."""
    return record.person_id is None and private_storage().exists(held_path(record))


@transaction.atomic
def file_on(record, person):
    """File a held e-mail on the patient a person picked."""
    record = LabMessage.objects.select_for_update().get(pk=record.pk)
    if not held(record):
        raise ValidationError(_("This e-mail from the lab is already filed."))
    with private_storage().open(held_path(record)) as f:
        msg = email.message_from_bytes(f.read())
    record.person = person
    _file_parts(record, msg, person, "From the lab")
    transaction.on_commit(lambda: private_storage().delete(held_path(record)))
    return record


def _file_parts(record, msg, person, note):
    """Attachments into Documents → X-rays and scans, links as links; counts them on the record and saves it."""
    from apps.documents.models import Document
    from apps.documents.services import store, store_link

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
                store_link(person, url.rstrip(".,)"), Document.Folder.XRAY, title=record.subject[:100], notes=note[:250])
                record.links += 1
    record.save()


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
            for num in data[0].split():
                _status, parts = imap.fetch(num, "(RFC822)")
                with recorder.system():
                    if file_message(parts[0][1]):
                        handled += 1
        box.last_error = ""
    except (imaplib.IMAP4.error, OSError) as exc:
        box.last_error = str(exc)[:300]
    box.last_checked = timezone.now()
    with recorder.system():
        box.save()
    return handled
