"""Uploading into patient folders, and the folder overview including documents the CRM made itself."""

import hashlib
import uuid

from django.core.exceptions import ValidationError
from django.utils.translation import gettext as _

from apps.core.images import PHOTO_FORMATS, compact_photo, taken_on, thumbnail, validate_image

from .models import Document

MAX_MB = 30
PREVIEW_SIDE = 1280  # one preview, sharp enough on any screen, light enough for phones; shows HEIC everywhere
IMAGE_TYPES = {"JPEG": ("image/jpeg", "jpg"), "MPO": ("image/jpeg", "jpg"), "PNG": ("image/png", "png"),
               "WEBP": ("image/webp", "webp"), "HEIF": ("image/heic", "heic")}


def _kind(upload):
    """("application/pdf", "pdf") or the image type, judged by the content, never by the file name."""
    if upload.size > MAX_MB * 1024 * 1024:
        raise ValidationError(_("“%(name)s” is larger than %(mb)s MB.") % {"name": upload.name, "mb": MAX_MB})
    upload.seek(0)
    head = upload.read(5)
    upload.seek(0)
    if head == b"%PDF-":
        return "application/pdf", "pdf"
    try:
        validate_image(upload, MAX_MB, PHOTO_FORMATS)
    except ValidationError as exc:
        raise ValidationError(_("“%(name)s” is not a photo or PDF that can be stored.") % {"name": upload.name}) from exc
    from PIL import Image

    with Image.open(upload) as img:
        fmt = img.format
    upload.seek(0)
    return IMAGE_TYPES[fmt]


def _sha256(upload):
    digest = hashlib.sha256()
    upload.seek(0)
    for chunk in upload.chunks():
        digest.update(chunk)
    upload.seek(0)
    return digest.hexdigest()


def store(person, upload, folder, visit=None, notes="", date=None):
    """Store one uploaded file. Returns (document, created). The same file twice for a patient is stored only once."""
    if folder not in Document.Folder.values:
        raise ValidationError(_("Choose a folder."))
    content_type, ext = _kind(upload)
    sha = _sha256(upload)
    existing = Document.objects.filter(person=person, sha256=sha).first()
    if existing:
        return existing, False
    doc = Document(person=person, folder=folder, original_filename=(upload.name or "")[:255], content_type=content_type,
                   size=upload.size, sha256=sha, visit=visit, notes=notes[:250], is_sample=person.is_sample,
                   taken_on=date or (taken_on(upload) if content_type != "application/pdf" else None))
    if content_type != "application/pdf":
        doc.thumbnail.save("x.jpg", thumbnail(upload, max_side=PREVIEW_SIDE), save=False)
    # Photos are stored lighter (about a fifth of a phone photo, no visible difference); X-rays and scans stay
    # exactly as uploaded, because detail matters there. The fingerprint above is the upload's, so sending the
    # same photo again is still recognised.
    lighter = compact_photo(upload) if content_type != "application/pdf" and folder != Document.Folder.XRAY else None
    if lighter is not None:
        doc.content_type, doc.size = "image/jpeg", lighter.size
        doc.file.save(lighter.name, lighter, save=False)
    else:
        upload.name = f"{uuid.uuid4().hex}.{ext}"  # no patient names in stored file names
        doc.file.save(upload.name, upload, save=False)
    doc.save()
    return doc, True


def store_link(person, url, folder, title="", visit=None, notes="", date=None):
    """A scan or X-ray that lives online (a scanner's or lab's viewer): saved as a link. Returns (document, created)."""
    url = url.strip()
    if folder not in Document.Folder.values:
        raise ValidationError(_("Choose a folder."))
    sha = hashlib.sha256(url.encode()).hexdigest()
    existing = Document.objects.filter(person=person, sha256=sha).first()
    if existing:
        return existing, False
    doc = Document.objects.create(person=person, folder=folder, link=url, content_type="text/uri-list", sha256=sha,
                                  original_filename=(title.strip() or url)[:255], visit=visit, notes=notes[:250],
                                  taken_on=date, is_sample=person.is_sample)
    return doc, True


def generated(person):
    """Documents the CRM made or holds elsewhere, shown in their folders so everything is in one place."""
    from apps.finance.models import Expense
    from apps.quotations.models import QuotationVersion
    from apps.visits.models import Visit

    items = {"quotations": [], "reports": [], "payments": []}
    for v in (QuotationVersion.objects.filter(quotation__person=person, quotation__archived_at__isnull=True)
              .exclude(pdf="").select_related("quotation").order_by("-sent_at")):
        items["quotations"].append({"title": v.display_ref, "date": v.sent_at, "url_name": "quotations:pdf", "pk": v.pk,
                                    "kind": _("Preventiv PDF")})
    for visit in Visit.objects.filter(person=person, status=Visit.Status.DONE).order_by("-date"):
        items["reports"].append({"title": str(visit.label), "date": visit.date, "url_name": "visits:pdf", "pk": visit.pk,
                                 "kind": _("Visit PDF")})
    from apps.finance.models import Payment

    for p in Payment.objects.filter(person=person, status=Payment.Status.PAID).order_by("-date"):
        items["payments"].append({"title": f"{p.number} · {p.get_kind_display()}", "date": p.date,
                                  "url_name": "finance:payment_receipt", "pk": p.pk, "kind": _("Payment receipt")})
    for e in Expense.objects.filter(person=person).exclude(receipt="").order_by("-date"):
        items["payments"].append({"title": f"{e.get_category_display()} {e.description}".strip(), "date": e.date,
                                  "url_name": "finance:expense_receipt", "pk": e.pk, "kind": _("Expense receipt")})
    return items


def folders(person):
    """Every folder with its count of uploaded and generated documents."""
    counts = {}
    for folder in Document.objects.filter(person=person).values_list("folder", flat=True):
        counts[folder] = counts.get(folder, 0) + 1
    extra = generated(person)
    return [{"key": f.value, "label": f.label, "count": counts.get(f.value, 0) + len(extra.get(f.value, []))}
            for f in Document.Folder]
