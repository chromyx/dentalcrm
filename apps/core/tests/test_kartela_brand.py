"""KT1: the program is Kartela; a clinic's own name only comes from its settings (PLAN_KARTELA_BASE rule 3)."""
import re
from pathlib import Path

import pytest
from django.urls import reverse

from apps.core.models import ClinicSettings
from apps.core.templatetags.core_tags import app_short_name

ROOT = Path(__file__).resolve().parents[3]
TEXT = {".py", ".html", ".js", ".css", ".txt", ".webmanifest", ".json", ".svg"}
# The only places that may name DREAM: its own setup (seed_dream), the history of old database changes (migrations),
# tests, and reading what DREAM made before the rename (the old Google calendar).
ALLOWED = {"apps/gcal/services.py"}


def test_no_dream_in_the_program():
    found = []
    for folder in ("apps", "config", "templates", "static", "locale"):
        for path in (ROOT / folder).rglob("*"):
            rel = path.relative_to(ROOT).as_posix()
            if path.suffix not in TEXT or "/tests/" in rel or "/migrations/" in rel or "/seed_dream" in rel or rel in ALLOWED:
                continue
            for n, line in enumerate(path.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
                if re.search(r"dream", line, re.I):
                    found.append(f"{rel}:{n}")
    assert not found, found


def test_new_clinic_has_no_name_and_kartela_speaks(client, fresh_clinic):
    clinic = ClinicSettings.get()
    assert clinic.name == ""
    html = client.get(reverse("accounts:login")).content.decode()
    assert "Kartela" in html and "<title>" in html and "· Kartela</title>" in html
    manifest = client.get(reverse("core:manifest")).json()
    assert manifest["name"] == "Kartela" and manifest["short_name"] == "Kartela"


def test_the_clinic_keeps_its_name_beside_kartela(client, fresh_clinic):
    clinic = ClinicSettings.get()
    clinic.name = "BRIGHT SMILE DENTAL CLINIC"
    clinic.save()
    html = client.get(reverse("accounts:login")).content.decode()
    assert "BRIGHT SMILE DENTAL CLINIC · Kartela</title>" in html and "BRIGHT SMILE DENTAL CLINIC" in html
    manifest = client.get(reverse("core:manifest")).json()
    assert manifest["name"] == "BRIGHT SMILE DENTAL CLINIC" and manifest["short_name"] == "BRIGHT SMILE"


@pytest.mark.parametrize("name, short", [("", "Kartela"), ("Smile", "Smile"), ("DentalCareAlbaniaClinic", "DentalCareAl"),
                                         ("BRIGHT SMILE DENTAL CLINIC", "BRIGHT SMILE")])
def test_app_short_name(name, short):
    assert app_short_name(name) == short


def test_getting_started_asks_for_the_clinic_name(fresh_clinic):
    from apps.accounts.models import User
    from apps.core.views_settings import setup_steps

    clinic = ClinicSettings.get()
    clinic.tax_id, clinic.address, clinic.phone = "L123", "Rruga 1", "+355 4 000"
    owner = User.objects.create_user("o", password="x", is_superuser=True, is_staff=True)
    assert not setup_steps(clinic, owner)["steps"][0]["done"]
    clinic.name = "Smile"
    assert setup_steps(clinic, owner)["steps"][0]["done"]


def test_ui_kit_is_for_the_owner_only(client, db, django_user_model):
    client.force_login(django_user_model.objects.create_user("rec", password="x", role="staff"))
    assert client.get(reverse("core:ui_kit")).status_code == 404
    client.force_login(django_user_model.objects.create_user("own", password="x", role="owner"))
    page = client.get(reverse("core:ui_kit")).content.decode()
    assert "Kartela UI kit" in page and "--kt-navy" in page


def test_the_interface_font_and_logo_ship_with_the_program():
    css = (ROOT / "static" / "css" / "app.css").read_text()
    assert "InterVariable.woff2" in css and "--kt-navy: #0f1d2e" in css and "--kt-rose: #c4a3a3" in css
    assert (ROOT / "static" / "fonts" / "InterVariable.woff2").stat().st_size > 100_000
    assert (ROOT / "static" / "fonts" / "Inter-LICENSE.txt").exists()
    assert "fonts.googleapis" not in css  # stored with the program, no outside link


def test_brand_marks_and_the_small_tab_icon(client, fresh_clinic):
    """Owner 2026-12-12: coloured, navy-only and all-white marks; the browser tab gets the 32 px icon drawn with a wider
    gap between arm and stem (rounded corners, so its corners are see-through)."""
    import io

    from PIL import Image

    for name in ("kartela-mark", "kartela-mark-white", "kartela-mark-navy", "kartela-mark-all-white"):
        assert (ROOT / "static" / "brand" / f"{name}.svg").exists()
    assert "#C4A3A3" not in (ROOT / "static" / "brand" / "kartela-mark-navy.svg").read_text()
    with Image.open(io.BytesIO(client.get(reverse("core:app_icon", args=[32])).content)) as img:
        assert img.size == (32, 32) and img.convert("RGBA").getpixel((0, 0))[3] == 0
