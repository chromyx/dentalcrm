"""Old paper files, step 5: the review screen with Approve (import_row), Skip, Back to waiting, Next/Previous."""

from datetime import date
from decimal import Decimal

import pytest
from django.urls import reverse

from apps.documents.models import Document, PaperFile, PaperFilePhoto
from apps.documents.tests.test_paper_results import make_file
from apps.finance.models import Payment
from apps.people.models import Note, PatientProfile, Person

pytestmark = pytest.mark.django_db

READ = {"first_name": "Agron", "last_name": "Veizi", "phone": "0049 0177 9663611", "email": "", "address": "Wuppertal",
        "age": "65", "card_date": "24.04.2026", "paid": "900", "currency": "EUR", "paid_on": "", "note": "",
        "extra_kinds": ["date of birth"]}


@pytest.fixture
def owner(client, django_user_model):
    user = django_user_model.objects.create_user("owner_v", password="x" * 12, is_staff=True, is_superuser=True)
    client.force_login(user)
    return user


def read_file(fields=None, kinds=("card", "preventiv", "other")):
    pf = make_file(len(kinds), status=PaperFile.Status.READ)
    pf.fields_read = dict(fields or READ)
    pf.unsure = "house number"
    pf.save()
    for photo, kind in zip(pf.photos.all(), kinds):
        photo.kind = kind
        photo.save()
    return pf


def form(pf, action, **changes):
    data = {k: v for k, v in READ.items() if k != "extra_kinds"}
    data.update(changes, action=action)
    return data


def test_review_screen_shows_photos_fields_unsure_and_extra_kinds(client, owner):
    pf = read_file()
    body = client.get(reverse("documents:paper_file_review", args=[pf.pk])).content.decode()
    assert 'value="Agron"' in body and "house number" in body and "date of birth" in body
    for photo in pf.photos.all():
        assert reverse("documents:paper_file_photo", args=[photo.pk]) in body
    assert "Already in the CRM" not in body


def test_approve_makes_the_patient_documents_note_and_payment_once(client, owner):
    pf = read_file()
    res = client.post(reverse("documents:paper_file_review", args=[pf.pk]), form(pf, "approve", first_name="Agron "))
    assert res.status_code == 302
    pf.refresh_from_db()
    person = Person.objects.get()
    assert pf.status == PaperFile.Status.APPROVED and pf.person == person
    assert pf.fields_approved["first_name"] == "Agron" and pf.fields_read["first_name"] == "Agron"
    assert person.phone == "+491779663611"
    assert PatientProfile.objects.get(person=person).journey_stage == "completed"
    docs = Document.objects.filter(person=person)
    assert sorted(docs.values_list("folder", flat=True)) == ["medical", "other", "quotations"]
    assert set(docs.values_list("original_filename", flat=True)) == {"IMG_1.jpg", "IMG_2.jpg", "IMG_3.jpg"}
    assert all(d.taken_on == date(2026, 4, 24) for d in docs)
    payment = Payment.objects.get(person=person)
    assert (payment.amount, payment.currency, payment.date) == (Decimal("900"), "EUR", date(2026, 4, 24))
    assert Note.objects.filter(person=person).count() == 1

    # approving again (another tab, a double tap) adds nothing
    client.post(reverse("documents:paper_file_review", args=[pf.pk]), form(pf, "approve"))
    assert Person.objects.count() == 1 and Document.objects.count() == 3 and Payment.objects.count() == 1


def test_approve_with_problems_saves_nothing_and_keeps_the_typed_values(client, owner):
    pf = read_file()
    res = client.post(reverse("documents:paper_file_review", args=[pf.pk]),
                      form(pf, "approve", first_name="", last_name="", phone="12", paid="abc"))
    body = res.content.decode()
    assert res.status_code == 200 and "Not approved yet" in body and 'value="abc"' in body
    pf.refresh_from_db()
    assert pf.status == PaperFile.Status.READ and pf.fields_approved == {}
    assert not Person.objects.exists() and not Payment.objects.exists()


def test_existing_patient_is_shown_and_reused(client, owner):
    known = Person.objects.create(first_name="Agron", last_name="V.", phone="+491779663611")
    pf = read_file()
    body = client.get(reverse("documents:paper_file_review", args=[pf.pk])).content.decode()
    assert "Already in the CRM" in body and reverse("people:detail", args=[known.pk]) in body
    client.post(reverse("documents:paper_file_review", args=[pf.pk]), form(pf, "approve"))
    assert Person.objects.get() == known
    assert PaperFile.objects.get(pk=pf.pk).person == known


def test_skip_and_back_to_waiting_change_nothing_in_people_or_finance(client, owner):
    pf = read_file()
    url = reverse("documents:paper_file_review", args=[pf.pk])
    client.post(url, form(pf, "skip"))
    pf.refresh_from_db()
    assert pf.status == PaperFile.Status.SKIPPED
    client.post(url, form(pf, "waiting"))
    pf.refresh_from_db()
    assert pf.status == PaperFile.Status.WAITING
    assert not Person.objects.exists() and not Payment.objects.exists() and not Document.objects.exists()


def test_photo_kinds_change_and_not_this_patient_goes_back_to_waiting(client, owner):
    pf = read_file(kinds=("card", "card", "card"))
    first, second, third = pf.photos.all()
    data = form(pf, "skip", **{f"photo_{first.pk}": "preventiv", f"photo_{second.pk}": "card",
                               f"photo_{third.pk}": "out"})
    client.post(reverse("documents:paper_file_review", args=[pf.pk]), data)
    assert list(PaperFilePhoto.objects.filter(paper_file=pf).values_list("kind", flat=True)) == ["preventiv", "card"]
    taken = PaperFile.objects.get(is_loose=True)
    assert taken.status == PaperFile.Status.WAITING and list(taken.photos.all()) == [third]


def test_after_approve_the_next_read_file_opens_and_neighbours_link(client, owner):
    one, two = read_file(), read_file(dict(READ, first_name="Eda", phone="", last_name="Hoxha"))
    body = client.get(reverse("documents:paper_file_review", args=[one.pk])).content.decode()
    assert reverse("documents:paper_file_review", args=[two.pk]) in body
    res = client.post(reverse("documents:paper_file_review", args=[one.pk]), form(one, "approve"))
    assert res["Location"] == reverse("documents:paper_file_review", args=[two.pk])
    # an approved file shows the patient and has no buttons
    body = client.get(reverse("documents:paper_file_review", args=[one.pk])).content.decode()
    assert 'value="approve"' not in body and reverse("people:detail", args=[Person.objects.get().pk]) in body


def test_review_is_owner_only(client, django_user_model):
    pf = read_file()
    for name, flags in (("staff_v", {}), ("admin_v", {"is_staff": True})):
        user = django_user_model.objects.create_user(name, password="x" * 12, **flags)
        client.force_login(user)
        url = reverse("documents:paper_file_review", args=[pf.pk])
        assert client.get(url).status_code == 404
        assert client.post(url, form(pf, "approve")).status_code == 404
    assert not Person.objects.exists()
