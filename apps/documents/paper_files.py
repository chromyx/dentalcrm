"""Old paper files (docs/PLAN_PAPER_FILES.md): upload, batch out, results in ("mark as read"), review and approve.

The reader is swappable: today an AI in the owner's own session reads a downloaded batch and writes `results.json`;
later an automatic job may call an API. Both hand the same results shape to `apply_read_results`, nothing else.
"""

import io
import json
import re
import uuid
import zipfile
from collections import Counter

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Count, Max
from django.utils.translation import gettext as _
from PIL import Image, ImageOps

from apps.core.http import open_stored
from apps.core.images import PHOTO_FORMATS, compact_photo, extension, validate_image

from .models import PaperFile, PaperFilePhoto

MAX_MB = 30
BATCH_LONG_SIDE = 1400
PHOTOS_PER_PATIENT = 3          # a batch of N patients holds at most N × 3 photos (loose photos are sliced)
MAX_RESULTS_MB = 5
MAX_EXTRA_KINDS = 20
EXTRA_KIND_LENGTH = 80

# What the reader writes for each patient (same columns as the import_paper_cards Excel list).
READ_FIELDS = ("first_name", "last_name", "phone", "email", "address", "age", "card_date", "paid", "currency",
               "paid_on", "note")
ENTRY_KEYS = {"id", "unsure", "extra_kinds", "photos", *READ_FIELDS}
PATIENT_KEYS = ENTRY_KEYS - {"id"}
LOOSE_KEYS = {"id", "patients", "not_patient_photos"}
PHOTO_NAME = re.compile(r"^(\d+)_(\d+)\.jpe?g$", re.IGNORECASE)
SET_ASIDE_NOTE = "Not a patient file (reader)."
TAKEN_OUT_NOTE = "Photos taken out of another file in review."

RESULTS_EXAMPLE = {
    "files": [
        {"id": 12, "first_name": "", "last_name": "", "phone": "", "email": "", "address": "", "age": "",
         "card_date": "dd.mm.yyyy", "paid": "", "currency": "EUR or ALL", "paid_on": "", "note": "",
         "unsure": "", "extra_kinds": ["date of birth"], "photos": {"12_1.jpg": "card", "12_2.jpg": "preventiv"}},
        {"id": 7, "patients": [{"first_name": "", "last_name": "", "photos": {"7_1.jpg": "card", "7_2.jpg": "other"}}],
         "not_patient_photos": ["7_9.jpg"]},
    ]
}


# ---------------------------------------------------------------------------------------------------- page

def paper_file_counts():
    """Counts by status plus the total of active paper files."""
    counts = {s: 0 for s in PaperFile.Status.values}
    for row in PaperFile.objects.values("status").annotate(n=Count("id")):
        counts[row["status"]] = row["n"]
    counts["total"] = sum(counts.values())
    return counts


def extra_kinds_summary():
    """[(kind, count)] of kinds of information the reader found that the CRM has no field for yet."""
    tally = Counter()
    for fields in PaperFile.objects.exclude(fields_read={}).values_list("fields_read", flat=True):
        kinds = fields.get("extra_kinds") if isinstance(fields, dict) else None
        if isinstance(kinds, list):
            for kind in kinds:
                label = str(kind or "").strip()
                if label:
                    tally[label] += 1
    return sorted(tally.items(), key=lambda item: (-item[1], item[0].lower()))


# ---------------------------------------------------------------------------------------------------- upload

def _store_photo(paper_file, upload, order):
    sha = _upload_sha(upload)
    lighter = compact_photo(upload)
    photo = PaperFilePhoto(paper_file=paper_file, order=order, kind=PaperFilePhoto.Kind.CARD,
                           original_filename=(upload.name or "")[:255], sha256=sha)
    if lighter is not None:
        photo.file.save(lighter.name, lighter, save=False)
    else:
        upload.seek(0)
        photo.file.save(f"{uuid.uuid4().hex}.{extension(upload)}", upload, save=False)  # no names in stored files
    photo.save()
    return photo


def _upload_sha(upload):
    import hashlib

    digest = hashlib.sha256()
    upload.seek(0)
    for chunk in upload.chunks():
        digest.update(chunk)
    upload.seek(0)
    return digest.hexdigest()


@transaction.atomic
def store_paper_file_uploads(uploads, *, loose=False, into=None):
    """Store uploaded photos as a new paper file, or add them to the loose-photos file `into`.

    Every photo is checked first. Returns (paper_file or None, errors list)."""
    valid, errors, seen = [], [], set()
    for upload in uploads:
        try:
            validate_image(upload, MAX_MB, PHOTO_FORMATS)
        except ValidationError as exc:
            errors.append(f"{upload.name}: {' '.join(exc.messages)}")
            continue
        sha = _upload_sha(upload)
        twin = PaperFilePhoto.objects.filter(sha256=sha).first()
        if twin is not None or sha in seen:
            errors.append(_("“%(name)s” is already uploaded (paper file #%(id)s).")
                          % {"name": upload.name, "id": twin.paper_file_id if twin else "—"})
            continue
        seen.add(sha)
        valid.append(upload)
    if not valid:
        return None, errors
    if loose:
        valid.sort(key=lambda u: (u.name or "").lower())  # phone file names keep the order the photos were taken
    if into is not None:
        pf = into
        start = (PaperFilePhoto.all_objects.filter(paper_file=pf).aggregate(n=Max("order"))["n"] or 0) + 1
    else:
        pf = PaperFile.objects.create(is_loose=loose)
        start = 1
    for order, upload in enumerate(valid, start=start):
        _store_photo(pf, upload, order)
    return pf, errors


def open_loose_file(pk):
    """The loose-photos file an upload in several parts adds to (still waiting), or None."""
    return PaperFile.objects.filter(pk=pk, is_loose=True, status=PaperFile.Status.WAITING).first()


# ---------------------------------------------------------------------------------------------------- batch out

def photo_name(photo):
    """The photo's name in a batch ZIP and in results.json: `<file id>_<n>.jpg`, n = its place in the file."""
    return f"{photo.paper_file_id}_{photo.order}.jpg"


def _resized_jpg_bytes(photo):
    """A stored photo as a JPEG of at most 1400 px on the long side (enough to read, light to send)."""
    with open_stored(photo.file) as fh, Image.open(fh) as img:
        img = ImageOps.exif_transpose(img).convert("RGB")
        img.thumbnail((BATCH_LONG_SIDE, BATCH_LONG_SIDE), Image.LANCZOS)
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=85, optimize=True)
        return buf.getvalue()


def build_waiting_batch_zip(limit=20):
    """A ZIP of the next waiting paper files: their photos (~1400 px JPEG, named `<file id>_<n>.jpg`) and files.json.

    At most `limit` files and `limit` × 3 photos: a big loose-photos file comes in slices, oldest photos first
    (`"partial": true` when more of it is left). Nothing changes status. Returns (zip bytes, file count) or (None, 0).
    """
    budget = limit * PHOTOS_PER_PATIENT
    chosen = []
    for pf in PaperFile.objects.filter(status=PaperFile.Status.WAITING).prefetch_related("photos").order_by(
            "created_at", "id"):
        photos = list(pf.photos.all())
        if not photos:
            continue
        take = photos[:budget] if pf.is_loose else photos
        if chosen and len(take) > budget:
            break
        chosen.append((pf, take, len(take) < len(photos)))
        budget -= len(take)
        if len(chosen) >= limit or budget <= 0:
            break
    if not chosen:
        return None, 0

    buf = io.BytesIO()
    manifest = {"files": [], "results_example": RESULTS_EXAMPLE,
                "how_to": "Read the photos as in docs/PATIENT_FILE.md (Old paper files), write results.json, "
                          "upload it on Settings → Old paper files."}
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for pf, photos, partial in chosen:
            meta = []
            for photo in photos:
                zf.writestr(photo_name(photo), _resized_jpg_bytes(photo))
                meta.append({"photo_id": photo.pk, "filename": photo_name(photo), "order": photo.order})
            manifest["files"].append({"id": pf.pk, "is_loose": pf.is_loose, "partial": partial, "photos": meta})
        zf.writestr("files.json", json.dumps(manifest, indent=2, ensure_ascii=False))
    return buf.getvalue(), len(chosen)


# ---------------------------------------------------------------------------------------------------- batch in

def load_results(upload):
    """The parsed content of an uploaded results.json. Raises ValidationError with a plain message."""
    if upload.size > MAX_RESULTS_MB * 1024 * 1024:
        raise ValidationError(_("The results file is larger than %(mb)s MB.") % {"mb": MAX_RESULTS_MB})
    try:
        return json.loads(upload.read().decode("utf-8-sig"))
    except (UnicodeDecodeError, ValueError):
        raise ValidationError(_("The results file is not valid JSON.")) from None


def _text(value):
    if value is None:
        return ""
    if isinstance(value, bool) or not isinstance(value, (str, int, float)):
        raise ValueError
    return str(value).strip()


class _Checker:
    """Checks a whole results file before anything is saved; collects every problem, file by file."""

    def __init__(self):
        self.errors = []

    def error(self, where, message):
        self.errors.append(f"{where}: {message}")

    def fields(self, where, data):
        """The patient fields of one entry as {field: text}, plus unsure and extra kinds."""
        fields = {}
        for key in READ_FIELDS:
            try:
                fields[key] = _text(data.get(key))
            except ValueError:
                self.error(where, _("“%(key)s” must be text.") % {"key": key})
        try:
            unsure = _text(data.get("unsure"))
        except ValueError:
            unsure = ""
            self.error(where, _("“%(key)s” must be text.") % {"key": "unsure"})
        kinds = data.get("extra_kinds") or []
        if not isinstance(kinds, list) or not all(isinstance(k, str) for k in kinds):
            self.error(where, _("“extra_kinds” must be a list of short texts."))
            kinds = []
        kinds = list(dict.fromkeys(k.strip()[:EXTRA_KIND_LENGTH] for k in kinds if k.strip()))[:MAX_EXTRA_KINDS]
        fields["extra_kinds"] = kinds
        return fields, unsure

    def photos(self, where, value, by_name, used):
        """{photo: kind} for the photo names given; each photo may be named only once in the file."""
        if value is None:
            return {}
        if not isinstance(value, dict):
            self.error(where, _("“photos” must map photo names to card, preventiv or other."))
            return {}
        kinds = {}
        for name, kind in value.items():
            photo = by_name.get(str(name).strip().lower())
            if photo is None:
                self.error(where, _("no photo called %(name)s in this file.") % {"name": name})
            elif kind not in PaperFilePhoto.Kind.values:
                self.error(where, _("%(name)s: the kind must be card, preventiv or other.") % {"name": name})
            elif photo.pk in used:
                self.error(where, _("%(name)s is given twice.") % {"name": name})
            else:
                used.add(photo.pk)
                kinds[photo] = kind
        return kinds

    def unknown_keys(self, where, data, allowed):
        for key in sorted(set(data) - allowed):
            self.error(where, _("unknown key “%(key)s”.") % {"key": key})


def apply_read_results(data):
    """Mark paper files as read from a reader's results (a dict {"files": [...]} or the list itself).

    The one way in for every reader (an AI session today, an automatic job later). Either everything is saved or,
    when any entry has a problem, nothing is and the problems are returned. Returns (files marked read, errors).
    A loose-photos entry splits its photos into one new paper file per patient; photos it does not mention stay
    waiting for a later batch, and `not_patient_photos` are set aside as Skipped.
    """
    entries = data.get("files") if isinstance(data, dict) else data
    if not isinstance(entries, list) or not entries:
        return 0, [_("The results file has no list of files (\"files\": [...]).")]
    check = _Checker()
    plans, seen = [], set()
    for number, entry in enumerate(entries, start=1):
        if not isinstance(entry, dict) or not isinstance(entry.get("id"), int) or isinstance(entry.get("id"), bool):
            check.error(_("Entry %(n)s") % {"n": number}, _("needs the file id as a number."))
            continue
        pk = entry["id"]
        where = _("File #%(id)s") % {"id": pk}
        if pk in seen:
            check.error(where, _("is in the results twice."))
            continue
        seen.add(pk)
        pf = PaperFile.objects.filter(pk=pk).first()
        if pf is None:
            check.error(where, _("no such paper file (or it was archived)."))
            continue
        allowed = (PaperFile.Status.WAITING,) if pf.is_loose else (PaperFile.Status.WAITING, PaperFile.Status.READ)
        if pf.status not in allowed:
            check.error(where, _("it is already %(status)s.") % {"status": pf.get_status_display().lower()})
            continue
        by_name = {photo_name(p).lower(): p for p in pf.photos.all()}
        used = set()
        if not pf.is_loose:
            check.unknown_keys(where, entry, ENTRY_KEYS)
            fields, unsure = check.fields(where, entry)
            plans.append(("file", pf, fields, unsure, check.photos(where, entry.get("photos"), by_name, used)))
            continue
        check.unknown_keys(where, entry, LOOSE_KEYS)
        patients = entry.get("patients", [])
        if not isinstance(patients, list):
            check.error(where, _("“patients” must be a list."))
            continue
        groups = []
        for n, patient in enumerate(patients, start=1):
            pwhere = _("File #%(id)s, patient %(n)s") % {"id": pk, "n": n}
            if not isinstance(patient, dict):
                check.error(pwhere, _("must be an object with the patient's fields."))
                continue
            check.unknown_keys(pwhere, patient, PATIENT_KEYS)
            fields, unsure = check.fields(pwhere, patient)
            photos = check.photos(pwhere, patient.get("photos"), by_name, used)
            if not patient.get("photos"):
                check.error(pwhere, _("has no photos."))
            groups.append((fields, unsure, photos))
        aside = entry.get("not_patient_photos") or []
        if not isinstance(aside, list):
            check.error(where, _("“not_patient_photos” must be a list of photo names."))
            aside = []
        aside_photos = check.photos(where, {name: PaperFilePhoto.Kind.OTHER for name in aside}, by_name, used)
        plans.append(("loose", pf, groups, list(aside_photos)))
    if check.errors:
        return 0, check.errors

    marked = 0
    with transaction.atomic():
        for plan in plans:
            if plan[0] == "file":
                pf, fields, unsure, kinds = plan[1:]
                _mark_read(pf, fields, unsure)
                for photo, kind in kinds.items():
                    if photo.kind != kind:
                        photo.kind = kind
                        photo.save()
                marked += 1
            else:
                loose, groups, aside = plan[1:]
                for fields, unsure, kinds in groups:
                    pf = PaperFile.objects.create()
                    _move_photos(pf, kinds)
                    _mark_read(pf, fields, unsure)
                    marked += 1
                if aside:
                    set_aside = PaperFile.objects.create(is_loose=True, status=PaperFile.Status.SKIPPED,
                                                         unsure=SET_ASIDE_NOTE)
                    _move_photos(set_aside, {photo: photo.kind for photo in aside})
                if not loose.photos.exists():
                    loose.archive()  # every photo now lives in a patient's paper file
    return marked, []


def _mark_read(pf, fields, unsure):
    pf.fields_read = fields
    pf.unsure = unsure
    pf.status = PaperFile.Status.READ
    pf.save()


def _move_photos(target, kinds):
    """Move photos ({photo: kind}) into `target`, numbered after its own photos, in their old order."""
    start = PaperFilePhoto.all_objects.filter(paper_file=target).aggregate(n=Max("order"))["n"] or 0
    for n, photo in enumerate(sorted(kinds, key=lambda p: (p.order, p.pk)), start=start + 1):
        photo.paper_file, photo.order, photo.kind = target, n, kinds[photo]
        photo.save()


# ---------------------------------------------------------------------------------------------------- review

def review_values(pf):
    """The form values for the review screen: what was approved, else what was read."""
    source = pf.fields_approved or pf.fields_read or {}
    return {key: str(source.get(key) or "") for key in READ_FIELDS}


def check_values(values):
    """(row, problems) for the values on the review form, with the same rules as the Excel import."""
    from apps.people.management.commands.import_paper_cards import clean_fields

    return clean_fields(values)


def already_in_crm(row):
    """The patient these values match in the CRM (same phone or email, else the exact same name), or None."""
    from apps.people.management.commands.import_paper_cards import existing_person

    if not (row["first_name"] or row["last_name"] or row["phone"] or row["email"]):
        return None
    return existing_person(row)


@transaction.atomic
def update_photos(pf, choices):
    """Apply the review screen's photo choices {photo id: card | preventiv | other | out}.

    "out" takes a photo out of this file into a new waiting loose-photos file, so it is read again later."""
    taken_out = []
    for photo in pf.photos.all():
        choice = choices.get(photo.pk)
        if choice == "out":
            taken_out.append(photo)
        elif choice in PaperFilePhoto.Kind.values and choice != photo.kind:
            photo.kind = choice
            photo.save()
    if taken_out:
        target = PaperFile.objects.create(is_loose=True, unsure=TAKEN_OUT_NOTE)
        _move_photos(target, {photo: photo.kind for photo in taken_out})
    return len(taken_out)


@transaction.atomic
def approve(pf, values):
    """Bring a reviewed paper file into the CRM: the patient (found or new), photos into Documents, payment, note.

    Reuses import_paper_cards.import_row, so approving twice or a patient already in the CRM adds nothing twice.
    Returns (person, created). Raises ValidationError with the problems when the values are not right yet."""
    from apps.people.management.commands.import_paper_cards import import_row

    pf = PaperFile.objects.select_for_update().get(pk=pf.pk)
    if pf.status == PaperFile.Status.APPROVED:
        raise ValidationError(_("This paper file is already approved."))
    row, problems = check_values(values)
    if problems:
        raise ValidationError(problems)
    photos = list(pf.photos.all())
    if not photos:
        raise ValidationError(_("This paper file has no photos."))
    for kind, key in ((PaperFilePhoto.Kind.CARD, "card_photos"), (PaperFilePhoto.Kind.PREVENTIV, "preventiv_photos"),
                      (PaperFilePhoto.Kind.OTHER, "other_photos")):
        row[key] = [p for p in photos if p.kind == kind]
    person, created = import_row(row)
    pf.fields_approved = {key: str(values.get(key) or "").strip() for key in READ_FIELDS}
    pf.person = person
    pf.status = PaperFile.Status.APPROVED
    pf.save()
    return person, created


def set_status(pf, status):
    """Skip a paper file, or put it back to waiting (it will come in the next batch). Approved files stay approved."""
    if pf.status == PaperFile.Status.APPROVED:
        raise ValidationError(_("This paper file is already approved."))
    pf.status = status
    pf.save()


def neighbours(pf):
    """(previous, next) paper file with the same status, by number."""
    same = PaperFile.objects.filter(status=pf.status, is_loose=pf.is_loose)
    return (same.filter(pk__lt=pf.pk).order_by("-pk").first(), same.filter(pk__gt=pf.pk).order_by("pk").first())


def next_to_review(after=None):
    """The next read paper file waiting for review (after `after`, else the first), or None."""
    queue = PaperFile.objects.filter(status=PaperFile.Status.READ, is_loose=False).order_by("pk")
    return (queue.filter(pk__gt=after.pk).first() if after else None) or queue.first()


# ---------------------------------------------------------------------------------------------------- reader key

def _key_hash(key):
    import hashlib

    return hashlib.sha256(key.encode()).hexdigest()


@transaction.atomic
def new_reader_key(user):
    """A new reader key for the Owner (the previous one stops working). Returns the key, shown only once."""
    import secrets

    from .models import PaperReaderKey

    for old in PaperReaderKey.objects.all():
        old.archive()
    key = "pfr_" + secrets.token_urlsafe(32)
    PaperReaderKey.objects.create(key_hash=_key_hash(key), created_by=user)
    return key


def turn_off_reader_key():
    from .models import PaperReaderKey

    for old in PaperReaderKey.objects.all():
        old.archive()


def active_reader_key():
    """The key that still works (not turned off, not older than its lifetime), or None."""
    from django.utils import timezone

    from .models import PaperReaderKey

    return PaperReaderKey.objects.select_related("created_by").filter(
        created_at__gt=timezone.now() - PaperReaderKey.LIFETIME).first()


def reader_for(authorization):
    """The Owner behind an `Authorization: Bearer <key>` header, or None. The key's creator must still be an
    active Owner, so a key stops working with its Owner account."""
    from django.utils import timezone

    from apps.audit import recorder

    from .models import PaperReaderKey

    scheme, _sep, key = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not key.strip():
        return None
    found = PaperReaderKey.objects.select_related("created_by").filter(key_hash=_key_hash(key.strip())).first()
    if found is None or found.expires_at <= timezone.now() or not (found.created_by.is_active
                                                                    and found.created_by.is_superuser):
        return None
    with recorder.system():
        found.last_used_at = timezone.now()
        found.save(update_fields=["last_used_at"])
    return found.created_by


# ---------------------------------------------------------------------------------------------------- approve all

def with_owner_rules(values):
    """The owner's approval rule (PATIENT_FILE.md, 2026-11-30): when the CRM already has a patient with the same full
    name but the card's phone (or email) matches nobody, the phone and email move into the note and are cleared, so
    the file joins that patient instead of making a duplicate. Returns the values to approve."""
    from apps.people.models import Person

    values = dict(values)
    if values.get("paid") and not (values.get("paid_on") or values.get("card_date")):
        # owner, 2026-11-30: an amount with no date anywhere goes into the note, not into Finances
        money = " ".join(str(values.get(k) or "").strip() for k in ("paid", "currency")).strip()
        values["note"] = " ".join(p for p in (values.get("note", "").strip(),
                                              f"Card shows {money} (no date on the card).") if p)
        values["paid"] = values["currency"] = values["paid_on"] = ""
    row, problems = check_values(values)
    if problems or not (row["first_name"] and row["last_name"]) or not (row["phone"] or row["email"]):
        return values
    if already_in_crm(row) is not None:
        return values  # the phone or email already finds the patient
    same_name = Person.all_objects.filter(first_name__iexact=row["first_name"], last_name__iexact=row["last_name"],
                                          merged_into__isnull=True).exists()
    if not same_name:
        return values
    moved = " ".join(f"{label} on the card: {values[key]}." for key, label in (("phone", "Phone"), ("email", "Email"))
                     if values.get(key))
    values["note"] = " ".join(part for part in (values.get("note", "").strip(), moved) if part)
    values["phone"] = values["email"] = ""
    return values


def approve_read_files(after=0, limit=15):
    """Approve the next `limit` read paper files (number above `after`) with the owner's rules, each on its own.

    Files whose values are not right (no name, a wrong date...) stay read and are returned with the reasons.
    Returns (approved count, [(paper file, problems)], last number handled, files left after it)."""
    queue = PaperFile.objects.filter(status=PaperFile.Status.READ, is_loose=False, pk__gt=after).order_by("pk")
    approved, problems, last = 0, [], after
    for pf in list(queue[:limit]):
        last = pf.pk
        try:
            approve(pf, with_owner_rules(review_values(pf)))
            approved += 1
        except ValidationError as exc:
            problems.append((pf, exc.messages))
    return approved, problems, last, queue.filter(pk__gt=last).count()
