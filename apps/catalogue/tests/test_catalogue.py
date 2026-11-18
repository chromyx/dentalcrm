from decimal import Decimal

import pytest
from django.urls import reverse
from django.utils import translation

from apps.audit.models import AuditLog
from apps.catalogue.models import Package, Service, ServiceCategory, TextBlock

pytestmark = pytest.mark.django_db


@pytest.fixture
def logged_in(client, django_user_model):
    client.force_login(django_user_model.objects.create_user("clinic", password="x" * 12, is_staff=True))
    return client


def row(prefix, **values):
    base = {"name_en": "", "name_it": "", "price": "0", "standard_price": "", "unit": "each", "category": "", "active": "on"}
    base.update(values)
    return {f"{prefix}-{k}": v for k, v in base.items() if v is not None}


class TestStartingData:
    def test_clinic_price_list_is_loaded(self):
        prices = {s.name_en: s.price for s in Service.objects.all()}
        assert prices["Premium titanium dental implant + abutment"] == Decimal("300")
        assert prices["Zirconia crown"] == Decimal("150")
        assert prices["Metal-ceramic crown"] == Decimal("90")
        assert prices["Filling / root-canal filling"] == Decimal("40")
        assert prices["Titanium bar / support structure"] == Decimal("250")
        assert Service.objects.get(name_en__startswith="Implant study").included

    def test_texts_from_clinic_preventivs_are_loaded(self):
        included = TextBlock.objects.get(kind="included")
        assert included.suggest_above == Decimal("3000")
        assert "Hotel per 3 notti" in included.body_it
        assert set(TextBlock.objects.filter(default_on=True).values_list("kind", flat=True)) == {"materials", "note", "warranty"}


class TestClinicPriceList2026:
    """The clinic's sheet of further treatments (2026-11-18), added next to what was already there."""

    def test_new_treatments_are_added_and_old_ones_kept(self):
        it = {s.name_it: s for s in Service.objects.all()}
        assert it["Innesto osseo"].price == Decimal("400") and it["Innesto osseo"].price_list_note == "not_included"
        assert (it["Solo innesto osseo"].price, it["Solo innesto osseo"].unit) == (Decimal("300"), "gram")
        assert (it["Sbiancamento"].price, it["Sbiancamento"].unit) == (Decimal("120"), "session")
        assert it["Dente in zirconia ZirconZahn Prettau"].price_list_note == "unless_mentioned"
        assert it["Perno implantare Hiossen"].price_list_note == ""
        assert it["Barra in titanio"].price == Decimal("700")
        assert Service.objects.get(name_en="Titanium bar / support structure").price == Decimal("250")  # kept
        assert Service.objects.count() == 8 + 29

    def test_running_it_again_adds_nothing_twice(self):
        from importlib import import_module

        from django.apps import apps as django_apps

        before = Service.objects.count()
        import_module("apps.catalogue.migrations.0007_clinic_price_list_2026_11").add(django_apps, None)
        assert Service.objects.count() == before


class TestPriceList:
    def test_italian_name_alone_is_enough(self, logged_in):
        response = logged_in.post(reverse("catalogue:services"), {"action": "add", **row("new", name_it="Pulizia profonda", price="80")})
        assert response.status_code == 302
        assert Service.objects.get(name_it="Pulizia profonda").name_en == "Pulizia profonda"

    def test_a_name_is_needed(self, logged_in):
        response = logged_in.post(reverse("catalogue:services"), {"action": "add", **row("new", price="80")})
        assert response.status_code == 200 and not Service.objects.filter(price=Decimal("80"), name_en="").exists()

    def test_page_lists_services_grouped(self, logged_in):
        html = logged_in.get(reverse("catalogue:services")).content.decode()
        assert "Zirconia crown" in html and "Implants" in html and "Prosthetics" in html

    def test_add_service_in_one_row(self, logged_in):
        cat = ServiceCategory.objects.get(name_en="Prosthetics")
        response = logged_in.post(reverse("catalogue:services"), {
            "action": "add", **row("new", name_en="E-max veneer", name_it="Faccetta in E-max", price="220", standard_price="400", category=cat.pk),
        })
        assert response.status_code == 302
        s = Service.objects.get(name_en="E-max veneer")
        assert (s.price, s.standard_price, s.category) == (Decimal("220"), Decimal("400"), cat)

    def test_edit_price_in_its_row_is_audited(self, logged_in):
        s = Service.objects.get(name_en="Zirconia crown")
        logged_in.post(reverse("catalogue:services"), {
            "action": "save", "pk": s.pk,
            **row(f"s{s.pk}", name_en=s.name_en, name_it=s.name_it, price="160", standard_price="300", category=s.category_id),
        })
        s.refresh_from_db()
        assert s.price == Decimal("160")
        assert AuditLog.objects.filter(object_id=str(s.pk), changes__price=["150.00", "160.00"]).exists()

    def test_invalid_row_shows_error_and_keeps_old_price(self, logged_in):
        s = Service.objects.get(name_en="Zirconia crown")
        response = logged_in.post(reverse("catalogue:services"), {
            "action": "save", "pk": s.pk,
            **row(f"s{s.pk}", name_en=s.name_en, price="-5", standard_price="10", category=s.category_id),
        })
        assert response.status_code == 200 and b"error" in response.content
        s.refresh_from_db()
        assert s.price == Decimal("150")

    def test_standard_price_cannot_be_below_price(self, logged_in):
        response = logged_in.post(reverse("catalogue:services"), {"action": "add", **row("new", name_en="X", price="300", standard_price="100")})
        assert response.status_code == 200 and not Service.objects.filter(name_en="X").exists()

    def test_inactive_hidden_unless_asked(self, logged_in):
        s = Service.objects.get(name_en="Metal-ceramic crown")
        s.active = False
        s.save()
        assert "Metal-ceramic crown" not in logged_in.get(reverse("catalogue:services")).content.decode()
        assert "Metal-ceramic crown" in logged_in.get(reverse("catalogue:services"), {"show": "all"}).content.decode()

    def test_remove_service_archives_it(self, logged_in):
        s = Service.objects.get(name_en="Metal-ceramic crown")
        logged_in.post(reverse("catalogue:service_archive", args=[s.pk]))
        assert not Service.objects.filter(pk=s.pk).exists() and Service.all_objects.filter(pk=s.pk).exists()

    def test_full_edit_page(self, logged_in):
        s = Service.objects.get(name_en="Zirconia crown")
        response = logged_in.post(reverse("catalogue:service_edit", args=[s.pk]), {
            "name_en": "Zirconia crown", "name_it": "Corona in zirconia", "unit": "each", "price": "150", "currency": "EUR",
            "warranty_en": "5 years", "warranty_it": "5 anni", "active": "on", "order": 0,
        })
        assert response.status_code == 302
        s.refresh_from_db()
        assert s.warranty_it == "5 anni"

    def test_names_follow_language_with_fallback(self):
        s = Service(name_en="Implant", name_it="Impianto")
        with translation.override("it"):
            assert str(s) == "Impianto"
        with translation.override("en"):
            assert str(s) == "Implant"
        assert Service(name_en="Only English").tr("name", "it") == "Only English"


class TestPackages:
    def test_create_package_with_lines_and_total(self, logged_in):
        implant = Service.objects.get(name_en__startswith="Premium titanium")
        crown = Service.objects.get(name_en="Zirconia crown")
        data = {
            "name": "All-on-4 upper", "description": "", "active": "on",
            "lines-TOTAL_FORMS": "3", "lines-INITIAL_FORMS": "0", "lines-MIN_NUM_FORMS": "1", "lines-MAX_NUM_FORMS": "1000",
            "lines-0-service": implant.pk, "lines-0-quantity": "4", "lines-0-visit_no": "1",
            "lines-1-service": crown.pk, "lines-1-quantity": "12", "lines-1-visit_no": "2",
            "lines-2-service": "", "lines-2-quantity": "1", "lines-2-visit_no": "",  # untouched empty row
        }
        assert logged_in.post(reverse("catalogue:package_new"), data).status_code == 302
        package = Package.objects.get()
        assert [(l.service, l.quantity, l.visit_no) for l in package.lines.all()] == [(implant, 4, 1), (crown, 12, 2)]
        assert package.total() == Decimal("3000")  # 4×300 + 12×150

    def test_package_needs_a_line(self, logged_in):
        data = {"name": "Empty", "active": "on", "lines-TOTAL_FORMS": "1", "lines-INITIAL_FORMS": "0",
                "lines-MIN_NUM_FORMS": "1", "lines-MAX_NUM_FORMS": "1000", "lines-0-service": "", "lines-0-quantity": ""}
        assert logged_in.post(reverse("catalogue:package_new"), data).status_code == 200
        assert not Package.objects.exists()

    def test_included_services_cost_nothing_in_total(self):
        package = Package.objects.create(name="P")
        package.lines.create(service=Service.objects.get(name_en__startswith="Implant study"), quantity=1)
        assert package.total() == Decimal("0")


class TestTextBlocks:
    def test_list_and_edit(self, logged_in):
        assert "Materials and quality" in logged_in.get(reverse("catalogue:texts")).content.decode()
        block = TextBlock.objects.get(kind="materials")
        logged_in.post(reverse("catalogue:text_edit", args=[block.pk]), {
            "kind": "materials", "title_en": "Materials", "title_it": "Materiali", "body_en": "Titanium.", "body_it": "Titanio.",
            "active": "on", "order": 0,
        })
        block.refresh_from_db()
        assert block.body_it == "Titanio." and block.default_on is False

    def test_new_text(self, logged_in):
        logged_in.post(reverse("catalogue:text_new"), {"kind": "other", "title_en": "Warranty", "body_en": "10 years.", "active": "on", "order": 9})
        assert TextBlock.objects.filter(title_en="Warranty").exists()
