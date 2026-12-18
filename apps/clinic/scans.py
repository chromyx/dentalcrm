"""L2 · scanner → patient chart → doctor (../Kartela_L2_scanner.md, ROADMAP_pilot_gates.md).

A visit orders a scan (`new_order`): an opaque code of this clinic, e.g. DRM-7K4QX9MB-T (prefix, 8 random letters
or digits, a check character over both), linked to the patient, the visit and the doctor. The lab writes the code on
its delivery (subject, text or file name). A scan e-mail is filed only when everything is exact:
- the source: a scan address of Settings → Lab mailbox, the top Authentication-Results line from the configured
  receiving server with dmarc=pass for the sender's domain (finance.bill_intake.aligned);
- exactly one code, of this clinic (prefix), valid (check character), of an open order;
- at least one file that can be kept (PDF, JPEG, PNG; others are named, never lost silently), each one whole: a file or
  an e-mail cut off on the way waits, and the full one sent again with the same code is filed and closes it (ID7).
Then, under the patient's and the order's locks, each file goes into the patient's Documents → X-rays and scans on
that visit, byte for byte (documents.services.store), the order is received and its doctor sees it once on Klinika.
Since 2026-12-17 (owner: the labs will not write codes) an e-mail without a code is filed by the patient's name in
its subject or file names: one patient with it → that chart; nobody → a new patient file to check; two or more, or no
name → it waits. WeTransfer links are kept as links. Never a finished visit, an appointment, a charge or a bill.
Anything else waits in Klinika → Lab scans with the reason; nothing reaches a chart until a person links it. Bills are
told apart before this (apps/clinic/lab.py, finance.bill_intake) and never come here."""

import hashlib
import re
import secrets
import unicodedata

from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.finance.bill_intake import NO_ID, _keep, aligned, content_hash
from apps.finance.models import lock_message

from .models import LabMailbox, ScanIntake, ScanOrder

ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # no 0/O, 1/I/L: read aloud or typed without mistakes
CODE = re.compile(r"(?<![A-Z0-9])([A-Z]{2,5})-([A-Z0-9]{8})-([A-Z0-9])(?![A-Z0-9])")
KEPT = (b"%PDF-", b"\xff\xd8\xff", b"\x89PNG\r\n\x1a\n")


def _check(prefix, body):
    return ALPHABET[sum((i + 1) * (ALPHABET.index(c) if c in ALPHABET else 37) for i, c in enumerate(prefix + body))
                    % len(ALPHABET)]


def valid(prefix, body, check):
    return all(c in ALPHABET for c in body) and _check(prefix, body) == check


@transaction.atomic
def new_order(visit, doctor=None, user=None, person=None):
    """Order a scan for a visit: a new code each time (several scans of one visit are several orders). With person and
    no visit: the order made for a scan that came by the patient's name."""
    box = LabMailbox.get()
    if not box.scans_ready:
        raise ValidationError(_("Set up scan orders first: Settings → Lab mailbox (scan addresses and code prefix)."))
    prefix = box.scan_prefix.strip().upper() or "LAB"
    person = person or visit.person
    for _attempt in range(5):
        body = "".join(secrets.choice(ALPHABET) for _ in range(8))
        try:
            with transaction.atomic():
                return ScanOrder.objects.create(code=f"{prefix}-{body}-{_check(prefix, body)}", person=person,
                                                visit=visit, doctor=doctor or (visit and visit.doctor), created_by=user)
        except IntegrityError:  # the same code drawn twice: draw again
            continue
    raise ValidationError(_("No free order code: try again."))


@transaction.atomic
def cancel_order(order):
    order = ScanOrder.objects.select_for_update().get(pk=order.pk)
    if order.status == ScanOrder.Status.OPEN:
        order.status = ScanOrder.Status.CANCELLED
        order.save()
    return order


def _texts(msg, subject):
    out = [subject]
    for part in msg.walk():
        if part.is_multipart():
            continue
        if part.get_filename():
            out.append(part.get_filename())
        elif part.get_content_type() == "text/plain":
            out.append((part.get_payload(decode=True) or b"").decode(part.get_content_charset() or "utf-8", "replace"))
    return " ".join(out).upper()


def _files(msg):
    kept, skipped = [], []
    for part in msg.walk():
        name = part.get_filename()
        if part.is_multipart() or not name:
            continue
        data = part.get_payload(decode=True) or b""
        (kept if data.startswith(KEPT) else skipped).append((name, data))
    return kept, [name for name, _data in skipped]


def _cut(data):
    """True when the file's own end is missing. Not by opening it: WeasyPrint lets Pillow open half an image."""
    if data.startswith(b"%PDF-"):
        return b"%%EOF" not in data[-2048:]
    if data.startswith(b"\x89PNG"):
        return b"IEND\xaeB`\x82" not in data
    return data.rfind(b"\xff\xd9") < data.rfind(b"\xff\xda")  # JPEG: an end after the start of the (last) picture


def _incomplete(msg, kept):
    """The names of the files that did not arrive whole; every name when the e-mail itself ends in the middle."""
    from email import errors

    broken = (errors.CloseBoundaryNotFoundDefect, errors.InvalidBase64PaddingDefect, errors.InvalidBase64LengthDefect)
    if any(isinstance(d, broken) for part in msg.walk() for d in part.defects):
        return [name for name, _data in kept]
    return [name for name, data in kept if _cut(data)]


def kept_files(intake):
    """[(name, bytes)] of a scan e-mail, to look at while it waits."""
    return _files(_message(intake))[0]


def receive(raw, msg, message_id, sender, subject):
    """One scan e-mail (inside the mailbox's transaction): the same Message-ID one delivery at a time, kept once by its
    Message-ID and attachment contents, then filed or held. Returns the ScanIntake, or None for the same e-mail
    again. The same Message-ID with other contents, or no Message-ID, waits for a person."""
    digest = content_hash(msg)
    lock_message(message_id)
    if ScanIntake.objects.filter(message_id=message_id, content_hash=digest).exists():
        return None
    earlier = ScanIntake.objects.filter(message_id=message_id).exists()
    try:
        with transaction.atomic():
            intake = ScanIntake.objects.create(message_id=message_id, content_hash=digest, sender=sender[:200],
                                               subject=subject[:300])
    except IntegrityError:
        return None
    intake.original.name = _keep("lab-mail", raw, ".eml")
    intake.files, intake.mentions = len(_files(msg)[0]), mentions(msg, subject)
    if earlier:
        return _hold(intake, "resent", message_id)
    if message_id.startswith(NO_ID):
        return _hold(intake, "noid")
    return process(intake)


def _hold(intake, reason, detail=""):
    intake.status, intake.reason, intake.detail = ScanIntake.Status.REVIEW, reason, str(detail)[:300]
    intake.save()
    return intake


def _message(intake):
    import email

    from apps.core.storage import private_storage

    with private_storage().open(intake.original.name, "rb") as fh:
        return email.message_from_bytes(fh.read())


# ---------- who may see what waits ----------

def _plain(text):
    return re.sub(r"[^A-Z0-9]", "", text.upper())


def mentions(msg, subject):
    """The codes of this clinic's orders named anywhere in an e-mail (subject, text, HTML, file names), however the dashes
    were typed. Kept when it arrives: filing may stop before an order is matched, and who may look depends on them."""
    html = [(p.get_payload(decode=True) or b"").decode(p.get_content_charset() or "utf-8", "replace")
            for p in msg.walk() if p.get_content_type() == "text/html" and not p.get_filename()]
    text = _plain(" ".join([_texts(msg, subject), *html]))
    return [code for code in ScanOrder.objects.values_list("code", flat=True) if _plain(code) in text]


def hidden_codes(request):
    """The orders of patients this login may not see (Owner-only ones, for everybody but the Owner)."""
    from apps.people.access import visible_people

    seen = visible_people(request, ScanOrder.objects.all(), "person__")
    return set(ScanOrder.objects.exclude(pk__in=seen.values("pk")).values_list("code", flat=True))


def is_hidden(row, hidden):
    """A scan, bill or failing e-mail that names a hidden order is the Owner's. One that cannot be read is too."""
    from apps.audit import recorder

    if not hidden:
        return False
    if row.mentions is None and getattr(row, "original", None):  # received before this was kept: read it once
        try:
            row.mentions = mentions(_message(row), row.subject)
        except Exception:  # noqa: BLE001 - the original is gone or unreadable: only the Owner looks at it
            return True
        with recorder.system():
            row.save(update_fields=["mentions"])
    order = getattr(row, "order", None)
    return row.mentions is None or bool(hidden & set(row.mentions)) or bool(order and order.code in hidden)


def _order_for(codes, prefix):
    """(order, reason, detail) for the codes found in the e-mail."""
    if not codes:
        return None, "nocode", ""
    if len(codes) > 1:
        return None, "codes", ", ".join("-".join(c) for c in sorted(codes))[:300]
    code = next(iter(codes))
    text = "-".join(code)
    if code[0] != prefix:
        return None, "clinic", text
    if not valid(*code):
        return None, "badcode", text
    order = ScanOrder.objects.filter(code=text).first()
    return (order, "", text) if order else (None, "unknown", text)


# ---------- by the patient's name (owner, 2026-12-17: the labs will not write codes) ----------

# words a lab puts in a subject next to the name: never taken as a name for a new patient
NOT_NAME = set("""SCAN SCANS SCANNER SKANER SKANERI SKANIM SKANIMI CBCT CEPH CEFALOMETRI CEFALOMETRIA CEPHALOMETRY OPG
RTG RX XRAY RAY RAYS RE FW FWD TR PER PACIENTI PACIENTJA PACIENTE PACIENT PATIENT PAZIENTE DR DOTT DOTTSSA DOKTOR
DOKTORESHA LAB LABORATORI STL DICOM PANORAMIKE PANORAMIC PANORAMICA ORTOPANTOMOGRAFIA TAC TC IMPRONTA IMPRONTE
INTRAORAL INTRAORALE ZIP PDF JPG JPEG PNG WETRANSFER FILE FILES DHE AND ED NGA FROM FOR""".split())
# a transfer's own link only (not WeTransfer's help or legal links), without the tracking part after "?"
LINK = re.compile(r"https?://(?:we\.tl/[\w-]+|(?:www\.)?wetransfer\.com/downloads/[0-9a-f]+(?:/[0-9a-f]+){1,2})", re.I)
# WeTransfer's notice, sent straight or forwarded: "genti7000@hotmail.com sent you petra kampmann via WeTransfer"
TRANSFER = re.compile(r"([^\s<>@:]+@[^\s<>@]+)\s+sent you\s+(.+?)\s+via WeTransfer\s*$", re.I)
MAX_TRANSFER = 1024 ** 3  # owner, 2026-12-17: a transfer is about 600 MB; limit 1 GB


def _fold(text):
    """Upper case, no accents (Ë → E, Ç → C), letters only: names typed with or without ë/ç match."""
    text = "".join(c for c in unicodedata.normalize("NFKD", text or "") if not unicodedata.combining(c)).upper()
    return " ".join(re.sub(r"[^A-Z]+", " ", text).split())


def _bodies(msg):
    return [(p.get_payload(decode=True) or b"").decode(p.get_content_charset() or "utf-8", "replace")
            for p in msg.walk() if p.get_content_type() in ("text/plain", "text/html") and not p.get_filename()]


def patients_named(text):
    """The patients whose first and last name (either order) are in the text."""
    from apps.people.models import Person

    words = f" {_fold(text)} "
    found = []
    for p in Person.objects.filter(patient__isnull=False).only("pk", "first_name", "last_name"):
        first, last = _fold(p.first_name), _fold(p.last_name)
        if first and last and (f" {first} {last} " in words or f" {last} {first} " in words):
            found.append(p)
    return found


def name_in(subject, any_case=False):
    """(first, last) read from a subject like "CBCT Arta Hoxha 12.12": 2–3 words left once the lab's words, numbers
    and dates are taken out; else None (then a person links it). any_case: a WeTransfer title ("petra kampmann")."""
    words = [w for w in re.findall(r"[^\W\d_]+", subject or "") if _fold(w) not in NOT_NAME and len(w) > 1]
    if not 2 <= len(words) <= 3 or not (any_case or all(w[0].isupper() for w in words)):  # "Pa kod" is no name
        return None
    return words[0].title(), " ".join(words[1:]).title()


def links(msg):
    """WeTransfer links in the e-mail's text, once each, in order."""
    return list(dict.fromkeys(m for text in _bodies(msg) for m in LINK.findall(text)))


def transfer(subject):
    """(the lab's address, the transfer's title) of a WeTransfer notice, forwarded or not; else None."""
    m = TRANSFER.search(subject or "")
    return (m.group(1).lower(), m.group(2).strip()) if m else None


def _order_by_name(intake, msg):
    """(order, reason, detail) for a scan e-mail without a code: the one patient named in the subject or file names
    (then the text); a patient file opened with the subject's name when nobody has it."""
    from django.utils.translation import override

    names = [p.get_filename() for p in msg.walk() if not p.is_multipart() and p.get_filename()]
    sent = transfer(intake.subject)
    # a transfer's title, or the subject of an e-mail that carries a transfer link ("ersi kosova"): any case
    name = name_in(sent[1], any_case=True) if sent else name_in(intake.subject, any_case=bool(links(msg)))
    # the e-mail's text only when the subject names nobody: a signature or a greeting is never a new patient
    texts = (sent[1],) if sent else (" ".join([intake.subject, *names]), "" if name else " ".join(_bodies(msg)))
    for text in texts:
        found = patients_named(text)
        if len(found) > 1:
            return None, "names", ", ".join(p.display_name for p in found)[:300]
        if found:
            return new_order(_latest_visit(found[0]), person=found[0]), "", ""
    if not name:
        return None, "noname", ""
    if not (_files(msg)[0] or links(msg)):  # nothing to file: no patient made for it
        return None, "type", ", ".join(_files(msg)[1])
    from apps.clinic.services import new_patient
    from apps.people.services import add_follow_up

    person = new_patient(first_name=name[0], last_name=name[1])
    with override("sq"):
        add_follow_up(person, timezone.localdate(), rule_key=f"lab-scan:{intake.pk}",
                      reason=_("New patient from a lab scan: check the name and add the phone."))
    return new_order(None, person=person), "", ""


def _latest_visit(person):
    return person.visits.exclude(date=None).order_by("-date", "-pk").first() or person.visits.order_by("-pk").first()


def _hidden():
    return ValidationError(_("No order has this code."))  # the same answer as for a code that does not exist


def process(intake, user=None, order=None, sees=None):
    """File the kept scan on its order's chart when everything is exact; else hold it. `order` given = a person linked
    it by hand (Link to an order): the source and the code in the e-mail are then that person's decision. `sees`
    (a person's action): a check that they may open the order's patient (Owner-only stays the Owner's)."""
    import hashlib

    from apps.documents.models import Document
    from apps.documents.services import store, store_link
    from apps.finance import ledger

    box, msg = LabMailbox.get(), _message(intake)
    if order is None:
        if not box.scans_ready:
            return _hold(intake, "off")
        sent = transfer(intake.subject)
        if not (box.allowed(intake.sender) and aligned(msg, box, intake.sender)):
            return _hold(intake, "source", intake.sender)
        # WeTransfer sends for anybody: only a transfer from the lab's own address (WeTransfer checks it with a code)
        if (sent and not box.allowed(sent[0])) or (not sent and intake.sender.lower().endswith("@wetransfer.com")):
            return _hold(intake, "source", sent[0] if sent else intake.sender)
        order, reason, detail = _order_for({m.groups() for m in CODE.finditer(_texts(msg, intake.subject))},
                                           box.scan_prefix.strip().upper())
        if reason == "nocode":
            order, reason, detail = _order_by_name(intake, msg)
        if reason:
            return _hold(intake, reason, detail)
    if sees is not None and not sees(order.person):
        raise _hidden()
    kept, skipped = _files(msg)
    online = links(msg)  # WeTransfer: a link on the patient's Documents, its files downloaded next to it (fetch_transfer)
    if not (kept or online):
        return _hold(intake, "type", ", ".join(skipped))
    if cut := _incomplete(msg, kept):
        return _hold(intake, "incomplete", f"{order.code} · {', '.join(cut)}")
    kept = list({hashlib.sha256(data).hexdigest(): (name, data) for name, data in kept}.items())  # one of each file
    ledger._lock_person(order.person)  # patient, then order, then the files: the order of visit saves and payments
    order = ScanOrder.objects.select_for_update().get(pk=order.pk)
    if order.status != ScanOrder.Status.OPEN:
        return _hold(intake, "cancelled" if order.status == ScanOrder.Status.CANCELLED else "received", order.code)
    for sha, _file in sorted(kept):
        lock_message(f"file:{sha}")  # two deliveries of the same bytes: one after the other
    known = Document.objects.filter(sha256__in=[sha for sha, _file in kept]).values_list("sha256", flat=True)
    if known:  # already on a chart (this one, another visit or another patient): never reused, never moved
        return _hold(intake, "known", ", ".join(name for sha, (name, _data) in kept if sha in set(known)))
    note = f"From the lab · {order.code}"
    try:
        with transaction.atomic():  # all the files or none; only documents made here belong to this scan
            docs = [store(order.person, SimpleUploadedFile(name, data), Document.Folder.XRAY, visit=order.visit,
                          notes=note) for _sha, (name, data) in kept]
            docs += [store_link(order.person, url, Document.Folder.XRAY, title=f"WeTransfer · {intake.subject}"[:255],
                                visit=order.visit, notes=note) for url in online]
            if not all(created for _doc, created in docs):
                raise ValidationError(_("This file is already on a chart."))
    except ValidationError as exc:  # a broken image or PDF: nothing on the chart, a person looks at it
        return _hold(intake, "type", " ".join(exc.messages))
    docs = [doc for doc, _created in docs]
    order.status = ScanOrder.Status.RECEIVED
    order.save()
    intake.order, intake.status, intake.reason = order, ScanIntake.Status.FILED, ""
    intake.detail = ", ".join(skipped)[:300]  # files that could not be kept (3D scans…): named, never lost silently
    intake.resolved_at, intake.resolved_by = timezone.now(), user
    intake.save()
    intake.documents.set(docs)
    from .tasks import fetch_transfer

    for doc in docs:
        if doc.is_link:
            transaction.on_commit(lambda pk=doc.pk: fetch_transfer.delay(pk))
    for half in ScanIntake.objects.select_for_update().filter(status=ScanIntake.Status.REVIEW, reason="incomplete",
                                                              detail__startswith=f"{order.code} · ").exclude(pk=intake.pk):
        half.status, half.resolved_at, half.resolved_by = ScanIntake.Status.DISMISSED, timezone.now(), user
        half.save()  # the full one arrived: nothing left to check
    return intake


@transaction.atomic
def retry(intake, user, sees=None):
    intake = ScanIntake.objects.select_for_update().get(pk=intake.pk)
    if intake.status != ScanIntake.Status.REVIEW or intake.reason in ("resent", "noid", "unlinked"):
        return intake
    return process(intake, user, sees=sees)


@transaction.atomic
def link(intake, code, user, sees=None):
    """A person checked the scan and links it to an open order of this clinic, by its code, or to a patient by the
    patient's first and last name (one patient only)."""
    intake = ScanIntake.objects.select_for_update().get(pk=intake.pk)
    if intake.status != ScanIntake.Status.REVIEW:
        return intake
    order = ScanOrder.objects.filter(code=" ".join((code or "").split()).upper()).first()
    if order is None:
        found = patients_named(code or "")
        if len(found) != 1 or (sees is not None and not sees(found[0])):
            raise ValidationError(_("Write an order code or the first and last name of one patient."))
        order = new_order(_latest_visit(found[0]), person=found[0], user=user)
    return process(intake, user, order=order, sees=sees)


@transaction.atomic
def unlink(intake, user, sees=None):
    """Correction: a filed scan was on the wrong order. The documents this scan made (never one already on the chart)
    are archived (kept, never deleted), the order waits again and the scan waits for the right order. In the history."""
    intake = ScanIntake.objects.select_for_update().get(pk=intake.pk)
    if intake.status != ScanIntake.Status.FILED:
        return intake
    if sees is not None and not sees(intake.order.person):
        raise _hidden()
    for doc in intake.documents.filter(notes=f"From the lab · {intake.order.code}"):
        doc.archive()
    order = ScanOrder.objects.select_for_update().get(pk=intake.order_id)
    order.status = ScanOrder.Status.OPEN
    order.save()
    intake.order, intake.seen_at, intake.resolved_at, intake.resolved_by = None, None, timezone.now(), user
    intake.documents.clear()
    return _hold(intake, "unlinked", order.code)


@transaction.atomic
def dismiss(intake, user):
    intake = ScanIntake.objects.select_for_update().get(pk=intake.pk)
    if intake.status == ScanIntake.Status.REVIEW:
        intake.status, intake.resolved_at, intake.resolved_by = ScanIntake.Status.DISMISSED, timezone.now(), user
        intake.save()
    return intake


def mark_seen(intake, user):
    """The order's doctor opened the new scan: the notice is gone (shown once)."""
    if intake.seen_at is None and intake.order and intake.order.doctor and intake.order.doctor.user_id == user.pk:
        intake.seen_at = timezone.now()
        intake.save(update_fields=["seen_at"])
    return intake


def fetch_transfer(pk):
    """Download the files behind a WeTransfer link (a link Document) next to it: in pieces, never all in memory, up to
    1 GB, byte for byte (a folder comes as one ZIP). WeTransfer has no public API any more: this is the call its own
    download page makes, so it may change; then the link stays on the patient to open by hand. Safe to run twice."""
    import json
    import tempfile
    import urllib.request
    import uuid

    from django.core.files import File

    from apps.audit import recorder
    from apps.documents.models import Document

    link = Document.objects.get(pk=pk)
    url = link.link
    if "://we.tl/" in url:  # a short link: where it leads
        with urllib.request.urlopen(urllib.request.Request(url, method="HEAD"), timeout=30) as r:
            url = r.geturl()
    m = re.search(r"/downloads/([0-9a-f]+)/([0-9a-f]+)(?:/([0-9a-f]+))?", url)
    if not m:
        return None
    body = {"intent": "entire_transfer", "security_hash": m.group(3) or m.group(2)}
    if m.group(3):
        body["recipient_id"] = m.group(2)
    ask = urllib.request.Request(f"https://wetransfer.com/api/v4/transfers/{m.group(1)}/download", method="POST",
                                 data=json.dumps(body).encode(), headers={"Content-Type": "application/json",
                                                                          "X-Requested-With": "XMLHttpRequest"})
    with urllib.request.urlopen(ask, timeout=30) as r:
        direct = json.loads(r.read())["direct_link"]
    digest, size = hashlib.sha256(), 0
    with urllib.request.urlopen(direct, timeout=60) as r, tempfile.TemporaryFile() as tmp:
        name = re.search(r'filename="?([^";]+)', r.headers.get("Content-Disposition", ""))
        name = name.group(1) if name else "wetransfer.zip"
        while chunk := r.read(1024 * 1024):
            size += len(chunk)
            if size > MAX_TRANSFER:  # too big to keep: the link stays, opened by hand
                return None
            digest.update(chunk)
            tmp.write(chunk)
        tmp.seek(0)
        head = tmp.read(4)
        tmp.seek(0)
        sha = digest.hexdigest()
        with transaction.atomic(), recorder.system():
            if Document.all_objects.filter(person=link.person_id, sha256=sha).exists():
                return None  # already there (run twice)
            ext = name.rsplit(".", 1)[-1].lower()[:8] if "." in name else "bin"
            doc = Document(person=link.person, folder=link.folder, visit=link.visit, notes=link.notes, size=size,
                           sha256=sha, original_filename=name[:255], is_sample=link.is_sample,
                           content_type="application/zip" if head == b"PK\x03\x04" else "application/octet-stream")
            doc.file.save(f"{uuid.uuid4().hex}.{ext}", File(tmp), save=False)  # no patient name in the stored name
            doc.save()
            for intake in ScanIntake.objects.filter(documents=link):  # a correction (unlink) archives it with the link
                intake.documents.add(doc)
    return doc
