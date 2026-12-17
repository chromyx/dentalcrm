"""3.4: the demo copy: a small made-up clinic that looks like a real one, rebuilt each night, never on a live clinic."""

import pytest
from django.conf import settings
from django.core.management import CommandError, call_command
from django.test import override_settings
from django.urls import reverse

from apps.clinic.models import Doctor, Receipt
from apps.clinic.services import due_reminders, today_appointments
from apps.core.models import ClinicPackage, ClinicSettings
from apps.core.modules import enabled
from apps.people.models import Lead, Person
from apps.visits.models import OrthoNote, Visit, VisitItem

pytestmark = pytest.mark.django_db
DEMO = override_settings(DEMO_PASSWORD="demo-only-pass-1")


@DEMO
def test_demo_fills_resets_and_looks_like_a_real_pro_clinic(django_user_model):
    call_command("load_local_demo")
    with pytest.raises(CommandError):
        call_command("load_local_demo")  # already there: only --reset fills again
    call_command("load_local_demo", "--reset")  # twice in a row is safe

    assert Person.all_objects.filter(is_sample=False).count() == 0
    patients = Person.all_objects.filter(is_sample=True, patient__isnull=False)
    assert 15 <= patients.count() <= 25 and Lead.objects.filter(converted_at__isnull=True).count() == 4
    assert patients.filter(international=True).count() == 2 and Receipt.objects.count() == 21
    assert VisitItem.objects.exclude(note="").count() >= 4 and OrthoNote.objects.count() == 1
    assert all(r.visit.is_sample for r in Receipt.objects.select_related("visit"))
    assert today_appointments().count() == 4 and due_reminders().exists()
    assert Visit.objects.filter(pricing=Visit.Pricing.AWAITING, items__isnull=False).distinct().count() == 1
    assert ClinicSettings.get().name == "Klinika Dentare Demo" and ClinicPackage.objects.get().plan == "pro"
    assert set(enabled()) >= {"preventiva", "leads", "campaigns", "travel"}
    assert set(Doctor.objects.filter(active=True).values_list("name", flat=True)) == {
        "Dr. Arta Leka", "Dr. Ilir Basha", "Dr. Elona Prifti"}  # none of DREAM's real doctors
    owner, admin, doctor = (django_user_model.objects.get(username=u) for u in ("pronari", "recepsioni", "doktori"))
    assert owner.is_superuser and admin.is_staff and not admin.is_superuser and not doctor.is_staff
    assert doctor.doctor.name == "Dr. Arta Leka" and doctor.check_password("demo-only-pass-1")

    call_command("purge_sample_data", "--yes")  # receipts included: nothing of the demo patients is left
    assert not Person.all_objects.exists() and not Receipt.objects.exists()


@DEMO
def test_every_main_page_opens_for_each_demo_role(client, django_user_model):
    call_command("load_local_demo")
    files = [reverse("people:detail", args=[p.pk]) for p in Person.objects.filter(patient__isnull=False)]
    for username in ("pronari", "recepsioni", "doktori"):
        client.force_login(django_user_model.objects.get(username=username))
        menu = client.get(reverse("clinic:home"))
        assert menu.status_code == 200
        pages = [item.url for item in menu.context["nav_items"]] + files + [reverse("catalogue:services")]
        assert len(menu.context["nav_items"]) >= 5
        for url in pages:
            assert client.get(url, follow=True).status_code == 200, (username, url)  # a doctor's Finances opens My money
        client.logout()


def test_never_on_a_live_clinic():
    with override_settings(SETTINGS_MODULE="config.settings.prod", DEMO_SITE=False), pytest.raises(CommandError):
        call_command("load_local_demo")


def test_never_on_a_copy_with_real_patients():
    Person.objects.create(first_name="Real", last_name="Patient")
    with pytest.raises(CommandError):
        call_command("load_local_demo")


@override_settings(DEMO_SITE=True, DEMO_PASSWORD="demo-only-pass-1")
def test_the_nightly_reset_also_removes_what_visitors_typed_in():
    call_command("load_local_demo")
    Person.objects.create(first_name="Typed", last_name="By a visitor")
    call_command("load_local_demo", "--reset")
    assert not Person.all_objects.filter(first_name="Typed").exists()


def test_the_demo_site_opens_in_albanian_whatever_the_browser(client):
    middleware = list(settings.MIDDLEWARE)
    middleware.insert(middleware.index("django.middleware.locale.LocaleMiddleware"), "apps.core.middleware.demo_language")
    with override_settings(MIDDLEWARE=middleware, LANGUAGE_CODE="sq"):
        page = client.get(reverse("accounts:login"), HTTP_ACCEPT_LANGUAGE="en")
        assert b'<html lang="sq"' in page.content
        client.cookies[settings.LANGUAGE_COOKIE_NAME] = "en"  # picked with the switch: kept
        assert b'<html lang="en"' in client.get(reverse("accounts:login"), HTTP_ACCEPT_LANGUAGE="en").content
