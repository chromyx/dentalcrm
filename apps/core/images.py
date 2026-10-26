"""Shared image checks and resizing. HEIC (iPhone) photos are readable thanks to pillow-heif."""

import io
import uuid
from datetime import date, datetime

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


EXTENSIONS = {"PNG": "png", "JPEG": "jpg", "MPO": "jpg", "WEBP": "webp", "HEIF": "heic"}


def extension(upload):
    """The file extension for an image that passed validate_image, taken from its content, never from its name."""
    upload.seek(0)
    with Image.open(upload) as img:
        fmt = img.format
    upload.seek(0)
    return EXTENSIONS[fmt]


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


def compact_photo(upload, max_side=2560, quality=85, keep_below=1_500_000):
    """A clinical photo made lighter for storage: upright, at most `max_side` pixels on the long side, JPEG at a
    quality where no difference is visible, location data (GPS) dropped. Returns a ContentFile, or None when the
    upload is already a small JPEG that needs nothing. X-rays are never passed here: they are kept exactly."""
    upload.seek(0)
    with Image.open(upload) as img:
        small_jpeg = img.format in ("JPEG", "MPO") and upload.size <= keep_below and max(img.size) <= max_side
        if small_jpeg:
            upload.seek(0)
            return None
        icc = img.info.get("icc_profile")
        img = ImageOps.exif_transpose(img)
        if img.mode in ("RGBA", "LA", "P"):
            background = Image.new("RGB", img.size, "white")  # photos have no transparency worth keeping
            img = img.convert("RGBA")
            background.paste(img, mask=img.getchannel("A"))
            img = background
        img = img.convert("RGB")
        img.thumbnail((max_side, max_side), Image.LANCZOS)
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=quality, optimize=True, progressive=True, **({"icc_profile": icc} if icc else {}))
    upload.seek(0)
    return ContentFile(buf.getvalue(), name=f"{uuid.uuid4().hex}.jpg")


def thumbnail(upload, max_side=480):
    """A small upright JPEG preview for browsing folders quickly. The original file is never changed."""
    upload.seek(0)
    with Image.open(upload) as img:
        img = ImageOps.exif_transpose(img).convert("RGB")
        img.thumbnail((max_side, max_side))
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=80)
    upload.seek(0)
    return ContentFile(buf.getvalue(), name=f"{uuid.uuid4().hex}.jpg")


def taken_on(upload):
    """The date the photo was taken, from the camera's EXIF data, or None."""
    try:
        upload.seek(0)
        with Image.open(upload) as img:
            exif = img.getexif()
            raw = exif.get_ifd(0x8769).get(36867) or exif.get(306)  # DateTimeOriginal, else DateTime
    except Exception:
        return None
    finally:
        upload.seek(0)
    try:
        parsed = datetime.strptime(str(raw).strip()[:19], "%Y:%m:%d %H:%M:%S").date()
    except (TypeError, ValueError):
        return None
    return parsed if date(1990, 1, 1) <= parsed <= date.today() else None
