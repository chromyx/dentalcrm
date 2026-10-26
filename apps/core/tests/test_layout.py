import pytest
from django.urls import reverse

from apps.core.navigation import NAV

pytestmark = pytest.mark.django_db


@pytest.fixture
def logged_in(client, django_user_model):
    client.force_login(django_user_model.objects.create_user("clinic", password="x" * 12, is_staff=True))
    return client


def test_every_menu_item_opens(logged_in):
    for item in NAV:
        response = logged_in.get(item.url)
        assert response.status_code == 200, item.slug


def test_menu_is_compact(logged_in):
    """Decided 2026-10-25: travel lives in Money, appointments in visits/Calendar, exports and integrations in Settings."""
    html = logged_in.get(reverse("core:home")).content.decode()
    for label in ["Today", "Leads", "Patients", "Preventivi", "Finances", "Calendar", "Campaigns", "Settings"]:
        assert label in html


def test_every_menu_section_is_built():
    from apps.core.navigation import PLANNED

    assert PLANNED == {}  # no "not built yet" pages left in the menu


def test_unknown_section_is_404(logged_in):
    assert logged_in.get(reverse("core:section", args=["nope"])).status_code == 404


def test_active_menu_item_is_marked(logged_in):
    import re

    html = logged_in.get(reverse("visits:calendar")).content.decode()
    assert re.search(r'aria-current="page">\s*<svg[^>]*>(?:(?!</a>).)*?</svg>\s*<span class="nav-label">Calendar</span>', html, re.S)


def test_switch_to_italian_and_back(logged_in):
    logged_in.post(reverse("set_language"), {"language": "it", "next": "/"})
    html = logged_in.get(reverse("core:home")).content.decode()
    assert "Oggi" in html and "Pazienti" in html and 'lang="it"' in html
    logged_in.post(reverse("set_language"), {"language": "en", "next": "/"})
    assert "Today" in logged_in.get(reverse("core:home")).content.decode()


def test_login_page_can_switch_language_before_login(client):
    client.post(reverse("set_language"), {"language": "it", "next": reverse("accounts:login")})
    assert "Chiedi all'amministratore" in client.get(reverse("accounts:login")).content.decode()


def test_phone_viewport_and_installable_manifest(client, logged_in):
    html = logged_in.get(reverse("core:home")).content.decode()
    assert 'name="viewport"' in html and 'rel="manifest"' in html
    client.logout()
    manifest = client.get(reverse("core:manifest"))
    assert manifest.status_code == 200
    data = manifest.json()
    assert data["display"] == "standalone"
    assert {icon["sizes"] for icon in data["icons"]} >= {"192x192", "512x512"}


def test_every_italian_text_is_translated_and_confirmed():
    """Guards the EN/IT promise (spec §4): no empty or 'fuzzy' (ignored) Italian entries."""
    import re
    from pathlib import Path

    po = (Path(__file__).resolve().parents[3] / "locale" / "it" / "LC_MESSAGES" / "django.po").read_text(encoding="utf-8")
    assert "#, fuzzy" not in po.split("\n\n", 1)[1]
    empty = re.findall(r'\nmsgid "(.+)"\nmsgstr ""\n\n', po) + re.findall(r'msgstr\[\d\] ""\n', po)
    assert not empty, empty
