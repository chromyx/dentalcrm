"""Shared image checks and resizing. HEIC (iPhone) photos are readable thanks to pillow-heif."""

import io
import uuid

from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.utils.translation import gettext as _
from PIL import Image, ImageOps
from pillow_heif import register_heif_opener

register_heif_opener()

PHOTO_FORMATS = {"PNG", "JPEG", "WEBP", "HEIF", "MPO"}


def validate_image(upload, max_mb, formats=PHOTO_FORMATS):
    """Raise ValidationError unless `upload` is a real image of an allowed format and size."""
    if upload.size > max_mb * 1024 * 1024:
        raise ValidationError(_("The image must be smaller than %(mb)s MB.") % {"mb": max_mb})
    try:
        upload.seek(0)
        with Image.open(upload) as img:
            fmt = img.format
            img.verify()
    except Exception as exc:
        raise ValidationError(_("This file is not a readable image.")) from exc
    finally:
        upload.seek(0)
    if fmt not in formats:
        raise ValidationError(_("This image type isn't supported. Use a photo (JPEG, PNG, WEBP or iPhone HEIC)."))


def profile_photo(upload, max_side=800):
    """Turn any accepted photo into a small upright JPEG for a profile picture.

    Profile pictures are display images only. Clinical photos keep their untouched original (step B4).
    """
    upload.seek(0)
    with Image.open(upload) as img:
        img = ImageOps.exif_transpose(img).convert("RGB")
        img.thumbnail((max_side, max_side))
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=85)
    return ContentFile(buf.getvalue(), name=f"{uuid.uuid4().hex}.jpg")
