"""Services for Old paper files: upload, batch export, results import, and review/approval."""

import io
import json
import uuid
import zipfile
from collections import Counter

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Count
from django.utils.translation import gettext as _
from PIL import Image, ImageOps

from apps.core.http import open_stored
from apps.core.images import PHOTO_FORMATS, compact_photo, extension, validate_image

from .models import PaperFile, PaperFilePhoto

MAX_MB = 30
BATCH_LONG_SIDE = 1400


def paper_file_counts():
    """Return counts by status plus total active paper files."""
    counts = {s: 0 for s in PaperFile.Status.values}
    for row in PaperFile.objects.values("status").annotate(n=Count("id")):
        counts[row["status"]] = row["n"]
    counts["total"] = sum(counts.values())
    return counts


def extra_kinds_summary():
    """Return [(kind, count)] for kinds of info the reader found that the CRM has no field for yet."""
    tally = Counter()
    for fields in PaperFile.objects.exclude(fields_read={}).values_list("fields_read", flat=True):
        if not isinstance(fields, dict):
            continue
        kinds = fields.get("extra_kinds") or []
        if isinstance(kinds, list):
            for kind in kinds:
                label = str(kind or "").strip()
                if label:
                    tally[label] += 1
    return sorted(tally.items(), key=lambda item: (-item[1], item[0].lower()))


@transaction.atomic
def store_paper_file_uploads(uploads, *, loose=False):
    """Store uploaded photos as a new PaperFile (or a loose-photo batch).

    Validates all uploads first; returns (paper_file_or_None, errors_list).
    """
    valid = []
    errors = []
    for upload in uploads:
        try:
            validate_image(upload, MAX_MB, PHOTO_FORMATS)
        except ValidationError as exc:
            errors.append(f"{upload.name}: {' '.join(exc.messages)}")
            continue
        valid.append(upload)

    if not valid:
        return None, errors

    # Sort loose uploads by filename so phone timestamps stay in sequence.
    if loose:
        valid.sort(key=lambda u: (u.name or "").lower())

    pf = PaperFile.objects.create(is_loose=loose)
    for order, upload in enumerate(valid, start=1):
        lighter = compact_photo(upload)
        photo = PaperFilePhoto(
            paper_file=pf,
            order=order,
            kind=PaperFilePhoto.Kind.CARD,
            original_filename=(upload.name or "")[:255],
        )
        if lighter is not None:
            photo.file.save(lighter.name, lighter, save=False)
        else:
            ext = extension(upload)
            upload.seek(0)
            photo.file.save(f"{uuid.uuid4().hex}.{ext}", upload, save=False)
        photo.save()
    return pf, errors


def _resized_jpg_bytes(photo):
    """Open a PaperFilePhoto from private storage and return a ~1400 px long-side JPEG."""
    with open_stored(photo.file) as fh:
        with Image.open(fh) as img:
            img = ImageOps.exif_transpose(img).convert("RGB")
            img.thumbnail((BATCH_LONG_SIDE, BATCH_LONG_SIDE), Image.LANCZOS)
            buf = io.BytesIO()
            img.save(buf, "JPEG", quality=85, optimize=True)
            return buf.getvalue()


def build_waiting_batch_zip(limit=20):
    """Build a ZIP of waiting PaperFile photos (~1400 px JPG) plus files.json.

    Returns (zip_bytes, file_count), or (None, 0) when there are no waiting files.
    """
    batch = list(
        PaperFile.objects.filter(status=PaperFile.Status.WAITING)
        .prefetch_related("photos")
        .order_by("created_at", "id")[:limit]
    )
    if not batch:
        return None, 0

    buf = io.BytesIO()
    manifest = {"files": []}
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for pf in batch:
            photos_meta = []
            for idx, photo in enumerate(pf.photos.all(), start=1):
                filename = f"{pf.pk}_{idx}.jpg"
                zf.writestr(filename, _resized_jpg_bytes(photo))
                photos_meta.append({"photo_id": photo.pk, "filename": filename, "order": photo.order})
            manifest["files"].append({"id": pf.pk, "is_loose": pf.is_loose, "photos": photos_meta})
        zf.writestr("files.json", json.dumps(manifest, indent=2))
    return buf.getvalue(), len(batch)
