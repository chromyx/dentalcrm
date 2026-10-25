"""Before/after comparison (spec §9, step B5): two of the patient's photos side by side, and one shareable image.

Nothing new is stored: a comparison is just the two chosen photos. The shared image carries no patient name.
"""

import io

from django.http import Http404
from django.utils import translation
from django.utils.formats import date_format
from django.utils.translation import gettext as _
from PIL import Image, ImageDraw, ImageFont

from .models import Document

FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
HEIGHT = 900  # each photo is scaled to this height in the shared image
BAND = 90


def photos(person):
    """The patient's photos with a preview, before-folder first, then after, then the rest; newest first in each."""
    order = {"before": 0, "after": 1}
    docs = [d for d in person.documents.exclude(thumbnail="") if d.is_image]
    return sorted(docs, key=lambda d: (order.get(d.folder, 2), -(d.taken_on or d.uploaded_at.date()).toordinal()))


def pick(person, before_id, after_id):
    """The chosen pair; by default the newest before photo and the newest after photo."""
    all_photos = photos(person)
    by_id = {str(d.pk): d for d in all_photos}
    before = by_id.get(str(before_id)) or next((d for d in all_photos if d.folder == "before"), None)
    after = by_id.get(str(after_id)) or next((d for d in all_photos if d.folder == "after"), None)
    return all_photos, before, after


def _font(size):
    try:
        return ImageFont.truetype(FONT, size)
    except OSError:
        return ImageFont.load_default()


def _label(doc):
    when = doc.taken_on or doc.uploaded_at.date()
    return date_format(when, "d.m.Y")


def image(person, before, after, clinic_name=""):
    """One JPEG: before on the left, after on the right, each with its label and date, in the patient's language."""
    if before is None or after is None or before.person_id != person.pk or after.person_id != person.pk:
        raise Http404
    panels = []
    for doc in (before, after):
        with doc.thumbnail.open("rb") as f, Image.open(f) as img:
            img = img.convert("RGB")
            width = round(img.width * HEIGHT / img.height)
            panels.append(img.resize((width, HEIGHT)))
    gap = 12
    canvas = Image.new("RGB", (panels[0].width + panels[1].width + gap, HEIGHT + BAND), "white")
    canvas.paste(panels[0], (0, 0))
    canvas.paste(panels[1], (panels[0].width + gap, 0))
    draw = ImageDraw.Draw(canvas)
    big, small = _font(34), _font(22)
    with translation.override(person.preferred_language or "it"):
        titles = (_("BEFORE"), _("AFTER"))
    x = 0
    for panel, doc, title in zip(panels, (before, after), titles):
        draw.text((x + 20, HEIGHT + 14), title, fill="#0f2a28", font=big)
        draw.text((x + 20, HEIGHT + 56), _label(doc), fill="#6b7a79", font=small)
        x += panel.width + gap
    if clinic_name:
        width = draw.textlength(clinic_name, font=small)
        draw.text((canvas.width - width - 20, HEIGHT + 56), clinic_name, fill="#6b7a79", font=small)
    buf = io.BytesIO()
    canvas.save(buf, "JPEG", quality=88)
    return buf.getvalue()
