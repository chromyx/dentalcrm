"""Small copies of the top of each paper-card photo (name, phone, age, address, date), so reading hundreds of cards
to fill the import list (import_paper_cards) costs little. Originals are not touched.

    python manage.py crop_card_tops photos/ tops/
"""

from pathlib import Path

from django.core.management.base import BaseCommand
from PIL import Image, ImageOps

import apps.core.images  # noqa: F401  (opens iPhone HEIC photos)

TOP = 0.5  # the header ends a little under halfway down the page (lower on photos taken at an angle)
WIDTH = 700


class Command(BaseCommand):
    help = "Save a small copy of the top part of every photo in a folder."

    def add_arguments(self, parser):
        parser.add_argument("photos")
        parser.add_argument("out")

    def handle(self, photos, out, **options):
        out = Path(out)
        out.mkdir(parents=True, exist_ok=True)
        count = 0
        for path in sorted(Path(photos).iterdir()):
            try:
                img = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
            except Exception:  # not a photo (a .txt, a folder): skip it
                continue
            top = img.crop((0, 0, img.width, int(img.height * TOP)))
            top.thumbnail((WIDTH, WIDTH))
            top.save(out / f"{path.stem}.jpg", quality=70)
            count += 1
        self.stdout.write(f"{count} photos cropped into {out}")
