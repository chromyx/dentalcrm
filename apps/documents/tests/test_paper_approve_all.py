"""Old paper files: Approve all read files, with the owner's rules, a few at a time."""

import pytest
from django.urls import reverse

from apps.documents.models import PaperFile
from apps.documents.tests.test_paper_results import make_file
from apps.people.models import Note, Person

pytestmark = pytest.mark.django_db


@pytest.fixture
def owner(client, django_user_model):
    user = django_user_model.objects.create_user("owner_a", password="x" * 12, is_staff=True, is_superuser=True)
    client.force_login(user)
    return user


def read(fields):
    pf = make_file(1, status=PaperFile.Status.READ)
    pf.fields_read = {"extra_kinds": [], **fields}
    pf.save()
    return pf


def approve_all(client, after=0):
    return client.post(reverse("documents:paper_files_approve_all"), {"after": after},
                       HTTP_ACCEPT="application/json").json()


def test_approves_every_read_file_and_lists_the_ones_with_problems(client, owner):
    good = read({"first_name": "Ana", "last_name": "Leka", "phone": "069 123 4567"})
    blurred = read({"first_name": "", "last_name": "", "unsure": "photo blurred"})
    body = approve_all(client)
    assert body["approved"] == 1 and body["left"] == 0
    assert [p["id"] for p in body["problems"]] == [blurred.pk]
    good.refresh_from_db()
    blurred.refresh_from_db()
    assert good.status == PaperFile.Status.APPROVED and good.person.first_name == "Ana"
    assert blurred.status == PaperFile.Status.READ
    assert approve_all(client)["approved"] == 0  # nothing approved twice


def test_same_full_name_with_another_phone_joins_the_existing_patient(client, owner):
    known = Person.objects.create(first_name="Agron", last_name="Veizi", phone="+355691111111")
    pf = read({"first_name": "Agron", "last_name": "Veizi", "phone": "069 222 2222", "note": "Bridge."})
    approve_all(client)
    pf.refresh_from_db()
    assert pf.person == known and Person.objects.count() == 1
    assert pf.fields_approved["phone"] == "" and "Phone on the card: 069 222 2222." in pf.fields_approved["note"]
    assert Note.objects.filter(person=known, text__contains="069 222 2222").exists()
    known.refresh_from_db()
    assert known.phone == "+355691111111"  # never overwritten


def test_works_in_chunks_and_continues_after_the_last_one(client, owner):
    files = [read({"first_name": f"P{n}", "last_name": "Test"}) for n in range(17)]
    first = approve_all(client)
    assert first["approved"] == 15 and first["left"] == 2 and first["after"] == files[14].pk
    second = approve_all(client, first["after"])
    assert second["approved"] == 2 and second["left"] == 0
    assert PaperFile.objects.filter(status=PaperFile.Status.APPROVED).count() == 17


def test_only_the_owner_can_approve_all(client, django_user_model):
    pf = read({"first_name": "Ana", "last_name": "Leka"})
    admin = django_user_model.objects.create_user("admin_a", password="x" * 12, is_staff=True)
    client.force_login(admin)
    assert client.post(reverse("documents:paper_files_approve_all")).status_code == 404
    pf.refresh_from_db()
    assert pf.status == PaperFile.Status.READ and not Person.objects.exists()


def test_paid_amount_without_any_date_goes_into_the_note(client, owner):
    from apps.finance.models import Payment

    pf = read({"first_name": "Arta", "last_name": "Hoxha", "phone": "069 333 3333", "paid": "10000",
               "currency": "ALL", "card_date": "", "paid_on": ""})
    body = approve_all(client)
    assert body["approved"] == 1 and body["problems"] == []
    pf.refresh_from_db()
    assert not Payment.objects.filter(person=pf.person).exists()
    assert "Card shows 10000 ALL (no date on the card)." in Note.objects.get(person=pf.person).text
