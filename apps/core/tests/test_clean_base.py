"""KT2: a new clinic starts clean (no DREAM data), with an optional starter kit; DREAM's setup comes from seed_dream."""
import pytest
from django.urls import reverse

from apps.catalogue.models import Service, TextBlock
from apps.clinic.models import Doctor
from apps.core.models import ClinicSettings
from apps.marketing.models import CampaignGroup
from conftest import FRESH


def test_the_migrations_alone_give_a_clean_clinic():
    assert FRESH["doctors"] == [] and FRESH["services"] == 0 and FRESH["categories"] == 0
    assert FRESH["texts"] == [] and FRESH["campaign_groups"] == []
    assert FRESH["lead_sources"] > 0  # good defaults for any clinic stay


def test_seed_dream_is_dreams_setup_and_safe_twice(fresh_clinic):
    from apps.core.management.commands.seed_dream import seed_dream

    seed_dream(warranty_pdf=False)
    counts = (Doctor.objects.count(), Service.objects.count(), TextBlock.objects.count(), CampaignGroup.objects.count())
    seed_dream(warranty_pdf=False)
    assert counts == (Doctor.objects.count(), Service.objects.count(), TextBlock.objects.count(), CampaignGroup.objects.count())
    assert counts[0] == 3 and counts[1] > 30 and counts[3] == 2
    clinic = ClinicSettings.get()
    assert clinic.name == "DREAM DENTAL CLINIC" and clinic.default_currency == "EUR" and clinic.international_part
    assert CampaignGroup.objects.get(words="IT").cost_per_lead is not None


def test_seed_dream_never_touches_a_clinic_that_has_its_name(fresh_clinic):
    from apps.core.management.commands.seed_dream import seed_dream

    fresh_clinic.name, fresh_clinic.default_currency = "Smile", "ALL"
    fresh_clinic.save()
    seed_dream(warranty_pdf=False)
    clinic = ClinicSettings.get()
    assert clinic.name == "Smile" and clinic.default_currency == "ALL"


@pytest.fixture
def owner_client(client, fresh_clinic, django_user_model):
    client.force_login(django_user_model.objects.create_superuser("own", password="x"))
    return client


@pytest.mark.parametrize("name", ["core:home", "clinic:home", "clinic:register", "people:patient_list", "quotations:list",
                                  "visits:calendar", "finance:overview", "core:settings", "catalogue:services",
                                  "clinic:doctors", "catalogue:texts"])
def test_every_page_opens_for_a_new_clinic(owner_client, name):
    response = owner_client.get(reverse(name), follow=True)
    assert response.status_code == 200
    assert "dream" not in response.content.decode().lower()


def test_starter_kit_adds_treatments_without_prices_once(owner_client):
    page = owner_client.get(reverse("catalogue:services")).content.decode()
    assert reverse("catalogue:starter") in page
    owner_client.post(reverse("catalogue:starter"))
    count = Service.objects.count()
    assert count >= 40 and not Service.objects.exclude(price=0).exists()
    assert Service.objects.filter(name_sq="Implant dentar", currency="ALL").exists()
    assert TextBlock.objects.filter(kind=TextBlock.Kind.CONSENT, title_sq__startswith="Pëlqim").count() == 1
    owner_client.post(reverse("catalogue:starter"))
    assert Service.objects.count() == count and TextBlock.objects.filter(kind=TextBlock.Kind.CONSENT).count() == 1


def test_staff_cannot_add_the_starter_kit(client, fresh_clinic, django_user_model):
    client.force_login(django_user_model.objects.create_user("rec", password="x"))
    client.post(reverse("catalogue:starter"))
    assert not Service.objects.exists()


def test_receipt_prefix_is_the_clinics_and_old_receipts_keep_theirs(fresh_clinic):
    from datetime import date

    from apps.clinic.services import _new_receipt
    from apps.people.models import Person
    from apps.visits.models import Visit

    person = Person.objects.create(first_name="Arta")
    first = _new_receipt(Visit.objects.create(person=person, number=1, date=date(2026, 5, 1)))
    fresh_clinic.receipt_prefix = "SM"
    fresh_clinic.save()
    second = _new_receipt(Visit.objects.create(person=person, number=2, date=date(2026, 5, 2)))
    first.refresh_from_db()
    assert (first.number, second.number) == ("K2026-0001", "SM2026-0002")


def test_thermal_logo_works_for_dark_and_light_logos(fresh_clinic):
    """Any clinic's logo prints black on white on the 80mm printer: white on a colour, or dark on white."""
    import io

    from django.core.files.base import ContentFile
    from PIL import Image, ImageDraw

    from apps.clinic.views import thermal_logo

    for background, ink in (("#C4A3A3", "white"), ("white", "#0F1D2E")):
        image = Image.new("RGB", (400, 160), background)
        ImageDraw.Draw(image).rectangle((100, 40, 300, 120), fill=ink)
        buf = io.BytesIO()
        image.save(buf, "PNG")
        fresh_clinic.logo.save("logo.png", ContentFile(buf.getvalue()), save=True)
        assert thermal_logo(fresh_clinic).startswith("data:image/png;base64,")


def test_patient_list_queries_do_not_grow_with_patients(owner_client, django_assert_max_num_queries):
    """KT12 speed: the money column and the "Still to pay" sort load everything in a few queries."""
    from decimal import Decimal

    from apps.finance.models import Payment
    from apps.people.models import Person
    from apps.people.services import make_patient

    def add(n):
        for i in range(n):
            person = Person.objects.create(first_name=f"P{i}{n}", last_name="Test")
            make_patient(person)
            Payment.objects.create(person=person, amount=Decimal("10"), currency="EUR", amount_eur=Decimal("10"))

    add(2)
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    with CaptureQueriesContext(connection) as few:
        owner_client.get(reverse("people:patient_list"), {"sort": "-balance"})
    add(12)
    with django_assert_max_num_queries(len(few) + 2):
        assert owner_client.get(reverse("people:patient_list"), {"sort": "-balance"}).status_code == 200


def test_a_clinic_without_leads_sees_no_lead_cards(owner_client):
    """International part off (a new clinic's default): Today and Settings show nothing about leads or Meta."""
    from apps.core.models import ClinicSettings

    clinic = ClinicSettings.get()
    clinic.international_part = True
    clinic.save()
    html = owner_client.get(reverse("core:home")).content.decode()
    assert 'id="newleads"' in html and "No answer, nothing planned" in html
    assert reverse("marketing:meta") in owner_client.get(reverse("core:settings")).content.decode()
    clinic.international_part = False
    clinic.save()
    html = owner_client.get(reverse("core:home")).content.decode()
    assert 'id="newleads"' not in html and "No answer, nothing planned" not in html and "Follow-ups" in html
    assert reverse("marketing:meta") not in owner_client.get(reverse("core:settings")).content.decode()
