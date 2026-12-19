"""Plan 2026-12-11 Part 3: medical history, tooth history, doctor logins, patient import, setup checklist and the
switch for the international part."""

from datetime import date

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from apps.clinic.models import Doctor
from apps.core.models import ClinicSettings
from apps.people.models import Note, Person
from apps.people.services import make_patient
from apps.people.views import tooth_history
from apps.visits.models import Visit, VisitItem

pytestmark = pytest.mark.django_db


@pytest.fixture
def owner(client, django_user_model):
    client.force_login(django_user_model.objects.create_superuser("owner", password="x" * 12))
    return client


@pytest.fixture
def arta():
    person = Person.objects.create(first_name="Arta", last_name="Hoxha", phone="+355691112233", allergies="Penicillin")
    make_patient(person)
    return person


def test_allergies_show_on_the_patient_file(owner, arta):
    page = owner.get(reverse("people:detail", args=[arta.pk])).content.decode()
    assert "med-alert" in page and "Penicillin" in page


def test_tooth_history_lists_each_tooth_oldest_first(arta):
    old = Visit.objects.create(person=arta, number=1, status=Visit.Status.DONE, date=date(2025, 3, 1))
    new = Visit.objects.create(person=arta, number=2, status=Visit.Status.DONE, date=date(2026, 1, 5))
    VisitItem.objects.create(visit=new, name="Crown", teeth=[16])
    VisitItem.objects.create(visit=old, name="Filling", teeth=[16, 21])
    history = dict(tooth_history(Visit.objects.filter(person=arta).prefetch_related("items")))
    assert list(history) == ["16", "21"]
    assert [r["name"] for r in history["16"]] == ["Filling", "Crown"]


def test_a_doctor_login_opens_on_their_own_calendar(client, django_user_model, arta):
    user = django_user_model.objects.create_user("dr.eda", password="x" * 12)
    eda = Doctor.objects.create(name="Eda", user=user)
    other = Doctor.objects.create(name="Bisera")
    client.force_login(user)
    assert client.get(reverse("core:home")).url == reverse("visits:calendar")
    assert client.get(reverse("visits:calendar")).context["doctor"] == eda
    assert client.get(reverse("visits:calendar"), {"doctor": ""}).context["doctor"] is None  # whole clinic on request
    Visit.objects.create(person=arta, number=1, status=Visit.Status.DONE, date=date(2026, 1, 5), doctor=other)
    mine = client.get(reverse("people:patient_list"), {"mine": "1"}).context["page"]
    assert list(mine) == []


def test_import_twice_creates_each_patient_once(owner, arta):
    csv = ("First name;Last name;Phone;Email;Date of birth;Allergies;Note\n"
           "Arta;Hoxha;+355691112233;arta@example.com;;;Came from DentalSoft\n"
           "Blerim;Kola;0691234567;;01.02.1980;Latex;\n"
           ";;;;;;\n"
           "Nobody;;12;;;;\n").encode()
    url = reverse("people:patient_import")
    for _ in range(2):
        response = owner.post(url, {"file": SimpleUploadedFile("list.csv", csv), "apply": "1"})
        assert len(response.context["bad"]) == 1  # the made-up phone number
    # K1b: the same name and phone is not proof (a family): Arta's row waits once in Duplicates, joined by hand
    from apps.people.models import ImportRow

    row = ImportRow.objects.get(status="review")
    owner.post(reverse("people:duplicates"), {"row": row.pk, "choice": f"same:{arta.pk}"})
    owner.post(url, {"file": SimpleUploadedFile("list.csv", csv), "apply": "1"})  # a third time: still nothing new
    blerim = Person.objects.get(first_name="Blerim")
    assert blerim.phone == "+355691234567" and blerim.allergies == "Latex" and blerim.date_of_birth == date(1980, 2, 1)
    assert Person.objects.get(pk=blerim.pk).is_patient
    arta.refresh_from_db()
    assert arta.email == "arta@example.com"  # filled in, never overwritten
    assert Person.objects.filter(first_name="Arta").count() == 1
    assert Note.objects.filter(person=arta, text="Came from DentalSoft").count() == 1


def test_import_brings_the_old_balance_once(owner, arta):
    from decimal import Decimal

    from apps.finance.services import price
    from apps.people.importer import BALANCE, money

    assert [money(v) for v in ("12.000", "12 000,50", "-3.500", 2500.5, "", "1,5")] == [
        Decimal("12000.00"), Decimal("12000.50"), Decimal("-3500.00"), Decimal("2500.50"), None, Decimal("1.50")]
    csv = ("first name,last name,phone,balance,currency\n"
           "Arta,Hoxha,+355691112233,12.000,Lek\n"
           "Dea,Lika,0691234568,-3.500,\n"
           "Ben,Ura,0691234569,abc,\n").encode()
    for _ in range(2):
        response = owner.post(reverse("people:patient_import"), {"file": SimpleUploadedFile("l.csv", csv), "apply": "1"})
        assert len(response.context["bad"]) == 1  # "abc" is not an amount
    from apps.people.models import ImportRow

    assert not VisitItem.objects.filter(visit__person=arta).exists()  # K1b: the same name and phone waits first
    owner.post(reverse("people:duplicates"), {"row": ImportRow.objects.get(status="review").pk, "choice": f"same:{arta.pk}"})
    item = VisitItem.objects.get(visit__person=arta, name=BALANCE)
    assert item.unit_price == Decimal("12000.00") and item.visit.currency == "ALL" and item.visit.status == Visit.Status.DONE
    assert price(arta)["total"] is not None
    dea = Person.objects.get(first_name="Dea")
    assert not VisitItem.objects.filter(visit__person=dea).exists()
    from apps.finance import ledger

    assert ledger.credit(dea) == {"ALL": Decimal("3500.00")}  # B2: credit as money, no longer only a note


def test_check_only_saves_nothing(owner):
    owner.post(reverse("people:patient_import"), {"file": SimpleUploadedFile("l.csv", b"first name,last name\nDea,Lika\n")})
    assert not Person.objects.filter(first_name="Dea").exists()


def test_import_is_owner_only(client, django_user_model):
    client.force_login(django_user_model.objects.create_user("coord", password="x" * 12, is_staff=True))
    assert client.get(reverse("people:patient_import")).status_code == 404


def test_setup_checklist_counts_what_is_left(owner):
    setup = owner.get(reverse("core:settings")).context["setup"]
    assert setup["left"] >= 1
    clinic = ClinicSettings.get()
    clinic.tax_id, clinic.address, clinic.phone = "L12345678A", "Rruga e Kavajës, Tiranë", "+355691112233"
    clinic.save()
    after = owner.get(reverse("core:settings")).context["setup"]
    assert after["left"] == setup["left"] - 1


def test_switching_off_the_international_part_hides_leads(owner):
    assert "leads" in [i.slug for i in owner.get(reverse("core:settings")).context["nav_items"]]
    clinic = ClinicSettings.get()
    clinic.international_part = False
    clinic.save()
    slugs = [i.slug for i in owner.get(reverse("core:settings")).context["nav_items"]]
    assert "leads" not in slugs and "campaigns" not in slugs and "patients" in slugs


def test_the_clinical_note_and_doctor_show_on_the_visits_tab(owner, arta):
    Visit.objects.create(person=arta, number=1, status=Visit.Status.DONE, date=date(2026, 1, 5),
                         doctor=Doctor.objects.create(name="Dr Test"), internal_note="Deep caries on 36, filled.")
    page = owner.get(reverse("people:detail", args=[arta.pk]), {"tab": "visits"}).content.decode()
    assert "Dr Test" in page and "Deep caries on 36" in page


def test_consent_form_prints_in_albanian_for_a_local_patient(owner, arta):
    from apps.catalogue.models import TextBlock

    block = TextBlock.objects.create(kind=TextBlock.Kind.CONSENT, title_en="Implant consent", body_en="I agree.",
                                     title_sq="Pëlqim për implant", body_sq="Unë pranoj.")
    page = owner.get(reverse("people:detail", args=[arta.pk]), {"tab": "documents", "folder": "consent"}).content.decode()
    assert reverse("documents:consent_pdf", args=[arta.pk, block.pk]) in page
    response = owner.get(reverse("documents:consent_pdf", args=[arta.pk, block.pk]))
    assert response["Content-Type"] == "application/pdf" and response.content.startswith(b"%PDF")
    from apps.documents import views
    assert "Unë pranoj." in _consent_html(views, arta, block)


def _consent_html(views, person, block):
    from unittest import mock

    with mock.patch("weasyprint.HTML") as html:
        html.return_value.write_pdf.return_value = b""
        request = mock.Mock(user=mock.Mock(is_superuser=True, is_staff=True))
        views.consent_pdf(request, person.pk, block.pk)
        return html.call_args.kwargs["string"]


def test_consent_texts_are_never_ticked_on_a_preventiv():
    from apps.catalogue.models import TextBlock
    from apps.quotations.services import create_quotation

    TextBlock.objects.create(kind=TextBlock.Kind.CONSENT, title_en="Consent", body_en="x", default_on=True)
    marco = Person.objects.create(first_name="Marco", international=True)
    version = create_quotation(marco)
    assert not version.texts.filter(source__kind=TextBlock.Kind.CONSENT).exists()


def test_merge_moves_everything_and_archives_the_duplicate(owner, arta):
    from decimal import Decimal

    from apps.finance.models import Payment

    copy = Person.objects.create(first_name="Arta", last_name="Hoxha", email="arta@example.com", conditions="Diabetes")
    make_patient(copy)
    Visit.objects.create(person=copy, number=1, status=Visit.Status.DONE, date=date(2025, 3, 1))
    Payment.objects.create(person=copy, amount=Decimal("50"), currency="EUR", date=date(2025, 3, 1))
    Note.objects.create(person=copy, text="From the paper card")
    owner.post(reverse("people:merge", args=[arta.pk]), {"other": copy.pk})
    arta.refresh_from_db()
    copy = Person.all_objects.get(pk=copy.pk)
    assert copy.merged_into == arta and copy.archived_at is not None
    assert arta.visits.count() == 1 and arta.payments.count() == 1
    assert Note.objects.filter(person=arta, text="From the paper card").exists()
    assert arta.email == "arta@example.com" and arta.conditions == "Diabetes" and arta.allergies == "Penicillin"


def test_merge_keeps_the_other_phone_as_second_phone(owner):
    keep = Person.objects.create(first_name="Tomin", phone="+355696007503")
    drop = Person.objects.create(first_name="Tomin", phone="+355692832350")
    owner.post(reverse("people:merge", args=[keep.pk]), {"other": drop.pk})
    keep.refresh_from_db()
    assert keep.phone == "+355696007503" and keep.phone_alt == "+355692832350"


def test_staff_cannot_merge(client, django_user_model, arta):
    client.force_login(django_user_model.objects.create_user("reception", password="x" * 12))
    other = Person.objects.create(first_name="Other")
    assert client.post(reverse("people:merge", args=[arta.pk]), {"other": other.pk}).status_code == 403
    assert Person.objects.get(pk=other.pk).merged_into is None


def test_the_international_switch_hides_menu_entries_only_and_the_plan_decides_the_rest(owner, arta, settings):
    """Owner, 2026-12-13: the switch only hides the menu entries; what a clinic may use is its plan (apps/core/modules)."""
    from apps.core.models import ClinicPackage

    settings.KARTELA_PLAN, settings.KARTELA_CONFIG_VERSION = "", 0
    clinic = ClinicSettings.get()
    clinic.international_part = False
    clinic.save()
    slugs = [i.slug for i in owner.get(reverse("core:settings")).context["nav_items"]]
    assert "leads" not in slugs and "campaigns" not in slugs
    assert 'id="newleads"' in owner.get(reverse("core:home")).content.decode()  # no plan: every module, as before
    assert owner.get(reverse("people:lead_board")).status_code == 200  # the switch never blocks a page
    assert "category=flight" in owner.get(reverse("people:detail", args=[arta.pk]) + "?tab=money").content.decode()

    ClinicPackage.objects.create(plan="klinika", config_version=1)  # the plan hides and blocks
    today = owner.get(reverse("core:home")).content.decode()
    assert 'id="newleads"' not in today and "No answer, nothing planned" not in today
    assert "Flight booked" not in owner.get(reverse("people:patient_list")).content.decode()
    assert "category=flight" not in owner.get(reverse("people:detail", args=[arta.pk]) + "?tab=money").content.decode()
    assert "Lead and campaign" not in owner.get(reverse("people:detail", args=[arta.pk]) + "?tab=details").content.decode()
    assert reverse("marketing:meta") not in owner.get(reverse("core:settings")).content.decode()


def test_every_menu_page_has_a_short_help_in_albanian(owner):
    from apps.core.navigation import HELP

    owner.post(reverse("set_language"), {"language": "sq"})
    for name in ("clinic:home", "people:patient_list", "quotations:list", "visits:calendar", "core:settings"):
        page = owner.get(reverse(name)).content.decode()
        assert 'class="page-help' in page, name
    assert "Pacient i ri" in owner.get(reverse("clinic:home")).content.decode()
    assert set(HELP) >= {"clinic", "dashboard", "patients", "quotations", "finance", "calendar", "settings"}
