"""Settings → Users: only administrators add and control people; no public sign-up."""

import pytest
from django.contrib.auth import get_user_model
from django.test import Client
from django.urls import reverse

pytestmark = pytest.mark.django_db
User = get_user_model()
GOOD = "a-long-passphrase-42"


@pytest.fixture
def admin(client):
    user = User.objects.create_user("owner", email="owner@example.com", password=GOOD, is_staff=True, is_superuser=True)
    client.force_login(user)
    return user


def test_there_is_no_public_sign_up(client):
    from django.urls import NoReverseMatch

    for name in ("accounts:signup", "accounts:register"):
        with pytest.raises(NoReverseMatch):
            reverse(name)
    assert client.get("/accounts/signup/").status_code in (302, 404)


def test_admin_adds_staff_who_can_log_in_and_cannot_open_users(client, admin):
    r = client.post(reverse("accounts:user_new"), {"action": "save", "username": "anna", "first_name": "Anna", "last_name": "R",
                                                   "email": "Anna@Example.com", "is_active": "on", "role": "staff", "password": GOOD})
    assert r.status_code == 302
    anna = User.objects.get(username="anna")
    assert not anna.is_staff and anna.email == "anna@example.com" and anna.check_password(GOOD)
    client.logout()
    r = client.post(reverse("accounts:login"), {"username": "anna", "password": GOOD})
    assert r.status_code == 302  # the real login page lets her in
    assert client.get(reverse("accounts:users")).status_code == 404  # staff can't manage users
    assert client.post(reverse("core:settings"), {"section": "details", "name": "X"}).status_code == 404
    for name in ("core:settings", "catalogue:texts", "backups:page", "marketing:meta"):
        assert client.get(reverse(name)).status_code == 404, name  # Settings is for administrators only
    assert client.get(reverse("audit:history")).status_code == 403  # "ask an administrator"
    assert client.get(reverse("catalogue:services")).status_code == 200  # staff change prices (owner, 2026-12-11)
    assert reverse("core:settings") not in client.get(reverse("core:home")).content.decode()  # not in the menu
    from apps.core.models import ClinicSettings
    assert ClinicSettings.get().name != "X"  # staff can't change settings


def test_weak_password_and_duplicate_email_refused(client, admin):
    r = client.post(reverse("accounts:user_new"), {"action": "save", "username": "b", "email": "owner@example.com",
                                                   "role": "staff", "password": "123"})
    assert r.status_code == 200 and not User.objects.filter(username="b").exists()


def test_reactivation_requires_fresh_login_on_every_staff_device(client, admin):
    staff = User.objects.create_user("desk", email="desk@example.com", password=GOOD)
    phone, desktop = Client(), Client()
    patients = reverse("people:patient_list")
    for device in (phone, desktop):
        device.force_login(staff)
        assert device.get(patients).status_code == 200
    edit = reverse("accounts:user_edit", args=[staff.pk])
    data = {"action": "save", "username": staff.username, "email": staff.email, "role": "staff"}
    assert client.post(edit, data).status_code == 302
    assert phone.get(patients).status_code == 302
    assert client.post(edit, {**data, "is_active": "on"}).status_code == 302
    # The desktop stayed idle throughout the pause.
    for device in (phone, desktop):
        assert device.get(patients).status_code == 302
        credentials = {"username": staff.username, "password": GOOD}
        assert device.post(reverse("accounts:login"), credentials).status_code == 302
        assert device.get(patients).status_code == 200
    assert client.get(reverse("accounts:users")).status_code == 200


def test_staff_disabled_by_admin_model_save_must_sign_in_again(client):
    user = User.objects.create_user("inactive-desk", password=GOOD)
    client.force_login(user)
    for active in (False, True):
        user.is_active = active
        user.save(update_fields=["is_active"])
    assert client.get(reverse("people:patient_list")).status_code == 302


def test_switch_off_and_new_password(client, admin):
    staff = User.objects.create_user("marco", email="m@example.com", password=GOOD)
    client.post(reverse("accounts:user_edit", args=[staff.pk]), {"action": "save", "username": "marco", "email": "m@example.com",
                                                               "role": "staff"})  # is_active unticked
    staff.refresh_from_db()
    assert not staff.is_active
    client.post(reverse("accounts:user_edit", args=[staff.pk]), {"action": "password", "password": "another-long-phrase-77"})
    staff.refresh_from_db()
    assert staff.check_password("another-long-phrase-77")


def test_admin_cannot_lock_themselves_out(client, admin):
    client.post(reverse("accounts:user_edit", args=[admin.pk]), {"action": "save", "username": "owner", "email": "owner@example.com",
                                                               "role": "staff"})
    admin.refresh_from_db()
    assert admin.is_staff and admin.is_active
