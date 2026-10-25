"""Generate temporary home-screen icons until the clinic's real logo is supplied (spec §4)."""

from django.conf import settings
from django.core.management.base import BaseCommand
from PIL import Image, ImageDraw, ImageFont

SIZES = {"icon-192.png": 192, "icon-512.png": 512, "apple-touch-icon.png": 180}
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"


class Command(BaseCommand):
    help = "Create placeholder app icons in static/icons/."

    def handle(self, *args, **options):
        out = settings.BASE_DIR / "static" / "icons"
        out.mkdir(parents=True, exist_ok=True)
        for name, size in SIZES.items():
            img = Image.new("RGB", (size, size), "#0f766e")
            draw = ImageDraw.Draw(img)
            font = ImageFont.truetype(FONT, int(size * 0.38))
            draw.text((size / 2, size / 2), "DD", font=font, fill="white", anchor="mm")
            img.save(out / name)
            self.stdout.write(f"wrote {name}")
