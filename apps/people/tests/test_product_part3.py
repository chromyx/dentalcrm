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
    blerim = Person.objects.get(first_name="Blerim")
    assert blerim.phone == "+355691234567" and blerim.allergies == "Latex" and blerim.date_of_birth == date(1980, 2, 1)
    assert Person.objects.get(pk=blerim.pk).is_patient
    arta.refresh_from_db()
    assert arta.email == "arta@example.com"  # filled in, never overwritten
    assert Person.objects.filter(first_name="Arta").count() == 1
    assert Note.objects.filter(person=arta, text="Came from DentalSoft").count() == 1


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
