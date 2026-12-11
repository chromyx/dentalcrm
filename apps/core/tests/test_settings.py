import io
from datetime import timedelta
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from apps.core.models import ClinicSettings, ExchangeRate

pytestmark = pytest.mark.django_db
URL = "/settings/"


@pytest.fixture
def logged_in(client, django_user_model):
    client.force_login(django_user_model.objects.create_user("clinic", password="x" * 12, is_staff=True, is_superuser=True))
    return client


def png(size=(40, 20), fmt="PNG"):
    buf = io.BytesIO()
    Image.new("RGB", size, "#967E80").save(buf, fmt)
    return buf.getvalue()


def test_settings_singleton_has_clinic_defaults(fresh_clinic):
    clinic = ClinicSettings.get()
    assert clinic.name == ""  # a new clinic types its own name (Getting started)
    assert clinic.default_currency == "ALL" and clinic.default_phone_region == "AL" and not clinic.international_part
    assert clinic.quote_validity_days == 7
    assert clinic.quote_reference_prefix == "P"
    assert clinic.included_services_threshold == Decimal("3000")
    ClinicSettings(name="Other").save()
    assert ClinicSettings.objects.count() == 1


def test_settings_page_needs_login(client):
    assert client.get(URL).status_code == 302


def test_save_clinic_details_and_name_appears_everywhere(logged_in):
    response = logged_in.post(URL, {
        "section": "details", "name": "Dream Dental Tirana", "address": "Rruga X 1, Tirana",
        "phone": "+355 69 000 0000", "email": "info@example.com", "website": "https://example.com",
    })
    assert response.status_code == 302
    assert ClinicSettings.get().address == "Rruga X 1, Tirana"
    assert "Dream Dental Tirana" in logged_in.get(reverse("core:home")).content.decode()


def test_invalid_email_is_rejected(logged_in):
    response = logged_in.post(URL, {"section": "details", "name": "X", "email": "not-an-email"})
    assert response.status_code == 200
    assert ClinicSettings.get().email == ""


def test_preventiv_defaults_validation(logged_in):
    data = {
        "section": "preventiv", "default_phone_region": "AL", "lead_stale_days": 3, "followup_after_quote_days": 2, "default_currency": "ALL", "quote_validity_days": 14,
        "quote_reference_prefix": "ddc", "included_services_threshold": "3500",
        "pdf_header_color": "#112233", "pdf_section_color": "#445566", "pdf_total_color": "#778899",
    }
    assert logged_in.post(URL, data).status_code == 302
    clinic = ClinicSettings.get()
    assert (clinic.default_currency, clinic.quote_validity_days, clinic.quote_reference_prefix) == ("ALL", 14, "DDC")
    assert clinic.pdf_show_cents is False  # unticked checkbox
    bad = {**data, "pdf_header_color": "red", "quote_reference_prefix": "DD-C"}
    response = logged_in.post(URL, bad)
    assert response.status_code == 200
    assert ClinicSettings.get().pdf_header_color == "#112233"


def test_logo_upload_is_private_and_replaceable(logged_in, client):
    upload = SimpleUploadedFile("logo.png", png(), content_type="image/png")
    assert logged_in.post(URL, {"section": "logo", "logo": upload}).status_code == 302
    first = ClinicSettings.get().logo.name
    assert first.startswith("branding/") and first.endswith(".png")

    response = logged_in.get(reverse("core:clinic_logo"))
    assert response.status_code == 200 and response["Content-Type"] == "image/png"
    assert b"".join(response.streaming_content).startswith(b"\x89PNG")

    logged_in.post(URL, {"section": "logo", "logo": SimpleUploadedFile("new.png", png((10, 10)), content_type="image/png")})
    clinic = ClinicSettings.get()
    assert clinic.logo.name != first
    assert not clinic.logo.storage.exists(first)  # old file cleaned up

    logged_in.logout()
    assert logged_in.get(reverse("core:clinic_logo")).status_code == 200  # public: the login page shows it


@pytest.mark.parametrize("content,name", [(b"<svg onload=alert(1)>", "x.svg"), (b"not an image", "x.png"), (png(fmt="GIF"), "x.gif")])
def test_logo_rejects_unsafe_or_wrong_files(logged_in, content, name):
    response = logged_in.post(URL, {"section": "logo", "logo": SimpleUploadedFile(name, content)})
    assert response.status_code == 200
    assert not ClinicSettings.get().logo


def test_logo_rejects_files_over_2mb(logged_in):
    big = SimpleUploadedFile("big.png", png() + b"0" * (2 * 1024 * 1024), content_type="image/png")
    response = logged_in.post(URL, {"section": "logo", "logo": big})
    assert b"smaller than 2 MB" in response.content


def test_remove_logo(logged_in):
    logged_in.post(URL, {"section": "logo", "logo": SimpleUploadedFile("l.png", png(), content_type="image/png")})
    name = ClinicSettings.get().logo.name
    logged_in.post(URL, {"section": "logo_remove"})
    clinic = ClinicSettings.get()
    assert not clinic.logo and not clinic.logo.storage.exists(name)


class TestExchangeRate:
    def test_new_rate_keeps_history(self, logged_in):
        logged_in.post(URL, {"section": "rate", "all_per_eur": "98.5000"})
        logged_in.post(URL, {"section": "rate", "all_per_eur": "97.2500", "note": "bank rate"})
        rates = list(ExchangeRate.objects.values_list("all_per_eur", flat=True))
        assert rates == [Decimal("97.2500"), Decimal("98.5000")]
        assert ExchangeRate.current().all_per_eur == Decimal("97.2500")

    def test_rate_at_a_past_moment(self):
        old = ExchangeRate.objects.create(all_per_eur=Decimal("100"), effective_from=timezone.now() - timedelta(days=10))
        ExchangeRate.objects.create(all_per_eur=Decimal("98"))
        assert ExchangeRate.current(at=timezone.now() - timedelta(days=5)) == old

    def test_rates_cannot_be_edited_or_deleted(self):
        rate = ExchangeRate.objects.create(all_per_eur=Decimal("98"))
        rate.all_per_eur = Decimal("1")
        with pytest.raises(ValidationError):
            rate.save()
        with pytest.raises(ValidationError):
            rate.delete()
        assert ExchangeRate.objects.get().all_per_eur == Decimal("98")

    @pytest.mark.parametrize("value", ["0", "-5", "abc", ""])
    def test_invalid_rates_rejected(self, logged_in, value):
        response = logged_in.post(URL, {"section": "rate", "all_per_eur": value})
        assert response.status_code == 200
        assert not ExchangeRate.objects.exists()

    def test_current_is_none_before_any_rate(self):
        assert ExchangeRate.current() is None



def test_app_icon_is_cut_square_served_publicly_and_can_be_removed(logged_in, client):
    from PIL import Image as PILImage

    from apps.core.models import ClinicSettings

    standard = client.get(reverse("core:app_icon", args=[192]))
    assert standard.status_code == 200 and standard["Content-Type"] == "image/png"
    logged_in.post(URL, {"section": "icon", "app_icon": SimpleUploadedFile("wide.png", png((900, 300)), content_type="image/png")})
    clinic = ClinicSettings.get()
    assert clinic.app_icon
    import io

    with PILImage.open(io.BytesIO(logged_in.get(reverse("core:app_icon", args=[180])).content)) as img:
        assert img.size == (180, 180)
    assert logged_in.get(reverse("core:app_icon", args=[77])).status_code == 404
    logged_in.post(URL, {"section": "icon_remove"})
    assert not ClinicSettings.get().app_icon


def test_new_install_starts_without_a_warranty_pdf(fresh_clinic):
    assert not fresh_clinic.warranty_pdf  # KT2: a new clinic uploads its own; DREAM's comes from seed_dream


def test_seed_dream_adds_the_warranty_pdf_without_a_history_entry(fresh_clinic):
    from apps.audit.models import AuditLog
    from apps.core.management.commands.seed_dream import seed_dream

    AuditLog.objects.all().delete()
    seed_dream()
    clinic = ClinicSettings.get()
    assert clinic.name == "DREAM DENTAL CLINIC" and clinic.warranty_pdf.name.endswith(".pdf")
    assert not AuditLog.objects.exists()  # DREAM's setup is the CRM's own work, never in the History
