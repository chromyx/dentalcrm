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


def test_menu_lists_all_spec_sections(logged_in):
    html = logged_in.get(reverse("core:home")).content.decode()
    for label in ["Dashboard", "Leads", "Patients", "Preventivs", "Appointments", "Travel",
                  "Payments and expenses", "Campaigns and analytics", "Documents and exports",
                  "Integrations", "Settings"]:
        assert label in html


def test_unbuilt_section_says_so_honestly(logged_in):
    html = logged_in.get(reverse("core:section", args=["quotations"])).content.decode()
    assert "Not built yet" in html and "A8" in html


def test_unknown_section_is_404(logged_in):
    assert logged_in.get(reverse("core:section", args=["nope"])).status_code == 404


def test_active_menu_item_is_marked(logged_in):
    html = logged_in.get(reverse("core:section", args=["travel"])).content.decode()
    assert 'aria-current="page"' in html


def test_switch_to_italian_and_back(logged_in):
    logged_in.post(reverse("set_language"), {"language": "it", "next": "/"})
    html = logged_in.get(reverse("core:home")).content.decode()
    assert "Bacheca" in html and "Pazienti" in html and 'lang="it"' in html
    logged_in.post(reverse("set_language"), {"language": "en", "next": "/"})
    assert "Dashboard" in logged_in.get(reverse("core:home")).content.decode()


def test_login_page_can_switch_language_before_login(client):
    client.post(reverse("set_language"), {"language": "it", "next": reverse("accounts:login")})
    assert "Accedi al CRM" in client.get(reverse("accounts:login")).content.decode()


def test_phone_viewport_and_installable_manifest(client, logged_in):
    html = logged_in.get(reverse("core:home")).content.decode()
    assert 'name="viewport"' in html and 'rel="manifest"' in html
    client.logout()
    manifest = client.get(reverse("core:manifest"))
    assert manifest.status_code == 200
    data = manifest.json()
    assert data["display"] == "standalone"
    assert {icon["sizes"] for icon in data["icons"]} >= {"192x192", "512x512"}
