"""KT3: every login has a role (Owner / Admin / Staff); Django's admin site is for Kartela's platform people only."""
import pytest
from django.conf import settings
from django.urls import reverse

from apps.accounts.models import User


@pytest.mark.parametrize("flags, role", [({"is_superuser": True, "is_staff": True}, "owner"), ({"is_staff": True}, "admin"),
                                         ({}, "staff")])
def test_a_login_made_the_old_way_gets_the_matching_role(db, flags, role):
    user = User.objects.create_user(f"u{role}", password="x", **flags)
    assert user.role == role
    assert user.is_owner == (role == "owner") and user.is_admin == (role in ("owner", "admin"))


def test_the_role_decides_not_the_flags(db):
    user = User.objects.create_user("deni", password="x", role="owner")
    assert user.is_owner and user.is_admin and not user.is_superuser and not user.is_staff
    user.role = "staff"
    user.save()
    assert not user.is_admin


@pytest.mark.parametrize("role", ["owner", "admin", "staff"])
def test_no_clinic_login_opens_djangos_admin_site(client, db, role):
    client.force_login(User.objects.create_user(f"c{role}", password="x", role=role))
    response = client.get("/" + settings.ADMIN_URL)
    assert response.status_code == 302 and "login" in response["Location"]


def test_platform_people_open_the_admin_site(client, db):
    client.force_login(User.objects.create_superuser("kartela", password="x"))
    assert client.get("/" + settings.ADMIN_URL).status_code == 200


def test_users_page_sets_the_role_and_never_the_platform_flags(client, db):
    client.force_login(User.objects.create_superuser("own", password="x"))
    response = client.post(reverse("accounts:user_new"), {
        "username": "bisi", "email": "bisi@example.com", "first_name": "B", "last_name": "H", "is_active": "on",
        "role": "owner", "password": "a-long-enough-password-1"})
    assert response.status_code == 302, response.content.decode()[:500]
    user = User.objects.get(username="bisi")
    assert user.role == "owner" and not user.is_superuser and not user.is_staff
    client.force_login(user)
    assert client.get(reverse("core:settings")).status_code == 200  # a clinic Owner sees all the clinic
    assert client.get("/" + settings.ADMIN_URL).status_code == 302  # but not Django's admin site
