"""Draw Kartela's app icons from the monogram in static/brand/kartela-mark.svg: a white K with the rose arm on a navy
square (docs/brand/README.md). The small favicon draws the mark larger, with a wider gap between arm and stem, so the
gap still shows at 24 px."""

import re
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand
from PIL import Image, ImageDraw

NAVY, ROSE, WHITE = "#0F1D2E", "#C4A3A3", "#FFFFFF"
# name: (size, mark width as a share of the icon, extra gap in mark units, rounded corners)
ICONS = {
    "icon-512.png": (512, 0.53, 0, False),  # full square: phones cut their own shape (maskable)
    "icon-192.png": (192, 0.53, 0, False),
    "apple-touch-icon.png": (180, 0.53, 0, False),
    "icon-32.png": (32, 0.74, 14, True),  # browser tab
}
SUPER = 8  # draw 8x larger, then shrink: smooth edges


def _points(d, steps=12):
    """The outline of an SVG path as points. Knows the commands the mark uses: M L H V C Z, upper and lower case."""
    tokens = re.findall(r"[MLHVCZmlhvcz]|-?\d*\.?\d+", d)
    pts, x, y, i, cmd = [], 0.0, 0.0, 0, None
    while i < len(tokens):
        if tokens[i].isalpha():
            cmd = tokens[i]
            i += 1
            if cmd in "Zz":
                continue
        n = [float(t) for t in tokens[i:i + {"M": 2, "L": 2, "H": 1, "V": 1, "C": 6}[cmd.upper()]]]
        i += len(n)
        rel = cmd.islower()
        c = cmd.upper()
        if c in "ML":
            x, y = (x + n[0], y + n[1]) if rel else n
            pts.append((x, y))
        elif c == "H":
            x = x + n[0] if rel else n[0]
            pts.append((x, y))
        elif c == "V":
            y = y + n[0] if rel else n[0]
            pts.append((x, y))
        else:
            p = [(x + n[k], y + n[k + 1]) if rel else (n[k], n[k + 1]) for k in (0, 2, 4)]
            x0, y0 = x, y
            for s in range(1, steps + 1):
                t = s / steps
                u = 1 - t
                pts.append((u**3 * x0 + 3 * u * u * t * p[0][0] + 3 * u * t * t * p[1][0] + t**3 * p[2][0],
                            u**3 * y0 + 3 * u * u * t * p[0][1] + 3 * u * t * t * p[1][1] + t**3 * p[2][1]))
            x, y = p[2]
    return pts


def mark_paths(svg_file):
    """(stem and leg, arm) path data and the viewBox width and height, from the mark's SVG."""
    text = Path(svg_file).read_text(encoding="utf-8")
    w, h = (float(v) for v in re.search(r'viewBox="0 0 ([\d.]+) ([\d.]+)"', text).groups())
    stem, arm = re.findall(r' d="([^"]+)"', text)
    return stem, arm, w, h


def draw_icon(svg_file, size, share, gap, rounded):
    stem, arm, w, h = mark_paths(svg_file)
    big = size * SUPER
    img = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    if rounded:
        draw.rounded_rectangle((0, 0, big - 1, big - 1), radius=int(big * 0.22), fill=NAVY)
    else:
        draw.rectangle((0, 0, big, big), fill=NAVY)
    scale = big * share / (w + gap)
    left = (big - (w + gap) * scale) / 2
    top = (big - (h + gap) * scale) / 2

    def place(points, dx=0.0, dy=0.0):
        return [(left + (px + dx) * scale, top + (py + dy) * scale) for px, py in points]

    draw.polygon(place(_points(stem), 0, gap), fill=WHITE)
    draw.polygon(place(_points(arm), gap, 0), fill=ROSE)  # arm moved up and right: a wider gap
    return img.resize((size, size), Image.LANCZOS)


class Command(BaseCommand):
    help = "Draw Kartela's app icons in static/icons/ from static/brand/kartela-mark.svg."

    def handle(self, *args, **options):
        svg = settings.BASE_DIR / "static" / "brand" / "kartela-mark.svg"
        out = settings.BASE_DIR / "static" / "icons"
        out.mkdir(parents=True, exist_ok=True)
        for name, (size, share, gap, rounded) in ICONS.items():
            icon = draw_icon(svg, size, share, gap, rounded)
            (icon if rounded else icon.convert("RGB")).save(out / name, optimize=True)
            self.stdout.write(f"wrote {name}")
