"""Owner, Admin and Staff (clinic, 2026-10-28): Admin works and sees, but never downloads or opens the Owner's settings."""

import pytest
from django.urls import reverse

from apps.people.models import Person

pytestmark = pytest.mark.django_db


@pytest.fixture
def admin(client, django_user_model):
    client.force_login(django_user_model.objects.create_user("admin1", password="x" * 12, is_staff=True))
    return client


def test_admin_sees_only_the_clinic_settings_and_downloads_nothing(admin):
    person = Person.objects.create(first_name="Anna", last_name="Rossi")
    owner_only = [reverse("accounts:users"), reverse("backups:page"), reverse("marketing:meta"), reverse("gcal:page")]
    for url in owner_only:
        assert admin.get(url).status_code == 404, url
    for url in [reverse("core:data"), reverse("core:patient_export", args=[person.pk])]:  # ID9: unless the Owner allows
        assert admin.get(url).status_code == 403, url
    for url in [reverse("core:settings"), reverse("catalogue:services"), reverse("catalogue:texts"), reverse("finance:overview"),
                reverse("audit:history")]:  # Admins see what staff did (owner, 2026-12-11)
        assert admin.get(url).status_code == 200, url
    page = admin.get(reverse("core:settings")).content.decode()
    for hidden in ("App icon", reverse("marketing:meta"), reverse("accounts:users"), reverse("backups:page")):
        assert hidden not in page, hidden
    for shown in ("Price list", "Preventiv texts", "Clinic details", "Logo", "Warranty PDF", "Preventiv defaults", "Exchange rate"):
        assert shown in page, shown
    assert admin.post(reverse("core:settings"), {"section": "icon_remove"}).status_code == 404
    csv = admin.get(reverse("finance:overview"), {"export": "csv"})
    assert csv["Content-Type"].startswith("text/html") and "Export to Excel" not in csv.content.decode()


def test_staff_has_no_settings(client, django_user_model):
    client.force_login(django_user_model.objects.create_user("staff1", password="x" * 12))
    assert client.get(reverse("core:settings")).status_code == 404


def test_owner_sets_roles(client, django_user_model):
    owner = django_user_model.objects.create_user("boss", email="b@example.com", password="x" * 12, is_staff=True, is_superuser=True)
    other = django_user_model.objects.create_user("ana", email="a@example.com", password="x" * 12)
    client.force_login(owner)
    for role, staff, superuser in (("admin", True, False), ("owner", True, True), ("staff", False, False)):
        client.post(reverse("accounts:user_edit", args=[other.pk]), {"username": "ana", "email": "a@example.com",
                                                                     "role": role, "is_active": "on"})
        other.refresh_from_db()
        assert (other.is_staff, other.is_superuser) == (staff, superuser), role


def test_owner_only_people_are_hidden_from_admin_on_every_page(admin):
    from datetime import date

    from apps.people.models import Person

    hidden = Person.objects.create(first_name="Marie", last_name="Furio", phone="+33656724383", owner_only=True)
    Person.objects.create(first_name="Old", last_name="Gone", owner_only=True, archived_at=__import__("django.utils.timezone", fromlist=["now"]).now())
    for name in ("people:edit", "people:photo"):
        assert admin.get(reverse(name, args=[hidden.pk])).status_code == 404, name
    for name in ("people:tags", "people:archive", "people:note_add", "people:remove_as_patient", "quotations:create"):
        assert admin.post(reverse(name, args=[hidden.pk])).status_code == 404, name
    assert admin.get(reverse("visits:create", args=[hidden.pk])).status_code == 404
    assert admin.get(reverse("finance:payment_create", args=[hidden.pk])).status_code == 404
    assert "Gone" not in admin.get(reverse("people:archived")).content.decode()
    assert date.today()
