"""Password recovery (owner, 2026-12-17): the Owner's reset on Settings → Users, "Forgot password?" by e-mail
to a confirmed address only, and the e-mail confirmation link."""

import re
from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache
from django.test import Client, override_settings
from django.urls import reverse
from django.utils import timezone

from apps.audit.models import AuditLog

pytestmark = pytest.mark.django_db
User = get_user_model()
GOOD, NEW = "a-long-passphrase-42", "brand-new-phrase-2026"


@pytest.fixture(autouse=True)
def fresh_limits():
    cache.clear()  # the hourly request counters live in the cache


@pytest.fixture
def owner(client):
    user = User.objects.create_user("owner", email="owner@example.com", password=GOOD, is_staff=True, is_superuser=True)
    client.force_login(user)
    return user


def confirmed(username, **extra):
    email = f"{username}@example.com"
    return User.objects.create_user(username, email=email, password=GOOD, email_confirmed=email, **extra)


def link_in(message):
    return re.search(r"https?://\S+", message.body).group(0).replace("http://testserver", "")


def lock_out(username):
    login = Client()
    for _ in range(5):
        login.post(reverse("accounts:login"), {"username": username, "password": "wrong-password-0"})
    assert login.post(reverse("accounts:login"), {"username": username, "password": GOOD}).status_code != 302


# --- The Owner's reset on Settings → Users ---

def test_owner_resets_staff_and_admin_recorded_without_the_password(client, owner):
    for user in (User.objects.create_user("desk", password=GOOD), User.objects.create_user("boss", password=GOOD, is_staff=True)):
        lock_out(user.username)
        r = client.post(reverse("accounts:user_edit", args=[user.pk]), {"action": "password", "password": NEW})
        assert r.status_code == 302
        user.refresh_from_db()
        assert user.check_password(NEW)
        entry = AuditLog.objects.filter(object_id=str(user.pk), changes__has_key="password").get()
        assert entry.user_label == "owner" and entry.changes["password"] == [None, "new password set by the Owner"]
        assert Client().post(reverse("accounts:login"), {"username": user.username, "password": NEW}).status_code == 302  # lock lifted
    assert NEW not in str(list(AuditLog.objects.values_list("changes", flat=True)))


def test_nobody_resets_an_owner_from_the_users_page(client, owner):
    other = User.objects.create_user("partner", email="p@example.com", password=GOOD, is_staff=True, is_superuser=True)
    for target in (owner, other):
        page = client.get(reverse("accounts:user_edit", args=[target.pk])).content.decode()
        assert 'value="password"' not in page and "Forgot password?" in page
        client.post(reverse("accounts:user_edit", args=[target.pk]), {"action": "password", "password": NEW})
        target.refresh_from_db()
        assert target.check_password(GOOD)


def test_admin_and_staff_cannot_reset_anyone(client):
    desk = User.objects.create_user("desk", password=GOOD)
    for role in ("admin", "staff"):
        client.force_login(User.objects.create_user(role, password=GOOD, is_staff=role == "admin"))
        assert client.post(reverse("accounts:user_edit", args=[desk.pk]), {"action": "password", "password": NEW}).status_code == 404
    desk.refresh_from_db()
    assert desk.check_password(GOOD)


# --- "Forgot password?" by e-mail ---

def test_forgot_password_by_email_end_to_end():
    user = confirmed("anna")
    lock_out("anna")
    client = Client()
    assert "Forgot password?" in client.get(reverse("accounts:login")).content.decode()
    r = client.post(reverse("accounts:password_reset"), {"email": "ANNA@example.com"})
    assert r.url == reverse("accounts:password_reset_done")
    assert len(mail.outbox) == 1 and mail.outbox[0].to == ["anna@example.com"]
    link = link_in(mail.outbox[0])
    form = client.get(link, follow=True)
    assert form.context["validlink"]
    r = client.post(form.redirect_chain[-1][0], {"new_password1": NEW, "new_password2": NEW})
    assert r.url == reverse("accounts:password_reset_complete")
    user.refresh_from_db()
    assert user.check_password(NEW)
    entry = AuditLog.objects.get(object_id=str(user.pk), changes__has_key="password")
    assert entry.user_label == "anna" and NEW not in str(entry.changes)
    assert Client().post(reverse("accounts:login"), {"username": "anna", "password": NEW}).status_code == 302  # axes lock lifted
    assert not Client().get(link, follow=True).context["validlink"]  # the link works once


def test_same_answer_and_no_mail_for_unknown_unconfirmed_or_switched_off():
    User.objects.create_user("unconfirmed", email="u@example.com", password=GOOD)
    confirmed("gone", is_active=False)
    for email in ("nobody@example.com", "u@example.com", "gone@example.com"):
        r = Client().post(reverse("accounts:password_reset"), {"email": email})
        assert r.status_code == 302 and r.url == reverse("accounts:password_reset_done")
    assert mail.outbox == []


def test_a_changed_email_needs_a_new_confirmation():
    user = confirmed("marco")
    user.email = "marco.new@example.com"
    user.save()
    Client().post(reverse("accounts:password_reset"), {"email": "marco.new@example.com"})
    Client().post(reverse("accounts:password_reset"), {"email": "marco@example.com"})
    assert mail.outbox == []


def test_requests_are_limited_per_address_and_per_device():
    confirmed("anna")
    for _ in range(5):
        r = Client().post(reverse("accounts:password_reset"), {"email": "anna@example.com"})
        assert r.url == reverse("accounts:password_reset_done")
    assert len(mail.outbox) == 3  # 3 an hour for one address
    cache.clear()
    mail.outbox.clear()
    for n in range(12):
        confirmed(f"p{n}")
        Client().post(reverse("accounts:password_reset"), {"email": f"p{n}@example.com"})
    assert len(mail.outbox) == 10  # 10 an hour from one device


@override_settings(EMAIL_BACKEND="django.core.mail.backends.console.EmailBackend", DEBUG=False)
def test_without_email_settings_the_page_sends_to_the_owner_and_nothing_goes_out(client, owner, capsys):
    confirmed("anna")
    anonymous = Client()
    page = anonymous.get(reverse("accounts:password_reset")).content.decode()
    assert "Ask the clinic" in page and 'name="email"' not in page
    anonymous.post(reverse("accounts:password_reset"), {"email": "anna@example.com"})
    assert "password/reset/" not in capsys.readouterr().out  # no link printed to the server log either
    assert "E-mail sending is not set up yet" in client.get(reverse("accounts:users")).content.decode()


def test_mail_server_failure_is_not_an_error_page(settings):
    settings.EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
    settings.EMAIL_HOST, settings.EMAIL_PORT, settings.EMAIL_TIMEOUT = "127.0.0.1", 9, 1  # nothing listens there
    confirmed("anna")
    r = Client().post(reverse("accounts:password_reset"), {"email": "anna@example.com"})
    assert r.url == reverse("accounts:password_reset_done")


# --- Confirming an e-mail ---

def test_new_person_gets_a_confirmation_link_and_users_page_shows_it(client, owner):
    client.post(reverse("accounts:user_new"), {"action": "save", "username": "nora", "email": "Nora@Example.com",
                                               "is_active": "on", "role": "staff", "password": GOOD})
    nora = User.objects.get(username="nora")
    assert not nora.email_verified and len(mail.outbox) == 1
    assert "not confirmed" in client.get(reverse("accounts:users")).content.decode()
    page = Client().get(link_in(mail.outbox[0]))  # opened on her phone, not logged in
    assert "E-mail confirmed" in page.content.decode()
    nora.refresh_from_db()
    assert nora.email_verified and nora.email_confirmed == "nora@example.com"
    assert AuditLog.objects.filter(object_id=str(nora.pk), user_label="nora", changes__has_key="email_confirmed").exists()


def test_old_tampered_or_outdated_links_confirm_nothing(client, owner):
    desk = User.objects.create_user("desk", email="desk@example.com", password=GOOD)
    client.post(reverse("accounts:user_edit", args=[desk.pk]), {"action": "confirm"})
    link = link_in(mail.outbox[0])
    desk.email = "desk2@example.com"
    desk.save()
    assert "does not work" in Client().get(link).content.decode()  # the link was for the old address
    assert "does not work" in Client().get(link[:-3] + "abc/").content.decode()
    client.post(reverse("accounts:user_edit", args=[desk.pk]), {"action": "confirm"})
    link = link_in(mail.outbox[1])
    later = timezone.now() + timedelta(days=4)
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("time.time", lambda: later.timestamp())
        assert "does not work" in Client().get(link).content.decode()  # older than 3 days
    desk.refresh_from_db()
    assert not desk.email_verified


def test_anyone_confirms_their_own_email_from_change_password(client):
    user = User.objects.create_user("desk", email="desk@example.com", password=GOOD)
    client.force_login(user)
    assert "Send me a confirmation link" in client.get(reverse("accounts:password_change")).content.decode()
    client.post(reverse("accounts:email_verify"))
    assert mail.outbox[0].to == ["desk@example.com"]
    client.get(link_in(mail.outbox[0]))
    assert "Send me a confirmation link" not in client.get(reverse("accounts:password_change")).content.decode()


# --- The operator panel and a paused copy keep recovery open ---

def test_recovery_pages_pass_the_operator_boundary(settings):
    user = confirmed("platform")
    settings.KARTELA_OPERATOR, settings.KARTELA_OPERATOR_ID = True, user.pk
    anonymous = Client()
    for name in ("accounts:password_reset", "accounts:password_reset_done", "accounts:password_reset_complete"):
        assert anonymous.get(reverse(name)).status_code == 200, name
    anonymous.post(reverse("accounts:password_reset"), {"email": "platform@example.com"})
    assert anonymous.get(link_in(mail.outbox[0]), follow=True).context["validlink"]
    assert anonymous.get(reverse("accounts:email_confirm", args=["x"])).status_code == 200
    operator = Client()
    operator.force_login(user)
    assert operator.get(reverse("accounts:password_change")).status_code == 200
    assert operator.post(reverse("accounts:email_verify")).status_code == 302
    other = Client()
    other.force_login(User.objects.create_user("someone", password=GOOD))
    assert other.get(reverse("accounts:password_change")).status_code == 404


def test_a_paused_copy_still_lets_people_recover(settings):
    settings.PAID_UNTIL, settings.PAID_GRACE_DAYS = timezone.localdate() - timedelta(days=30), 14
    confirmed("anna")
    client = Client()
    assert client.get(reverse("accounts:password_reset")).status_code == 200
    client.post(reverse("accounts:password_reset"), {"email": "anna@example.com"})
    assert client.get(link_in(mail.outbox[0]), follow=True).context["validlink"]


def test_second_password_box_says_type_it_again_in_albanian(client):
    """Owner, 2026-12-17: not Django's "Ripohim fjalëkalimi të ri"."""
    client.force_login(User.objects.create_user("desk", password=GOOD))
    client.cookies["django_language"] = "sq"
    page = client.get(reverse("accounts:password_change")).content.decode()
    assert "Shkruaje sërish fjalëkalimin e ri" in page and "Ripohim" not in page
