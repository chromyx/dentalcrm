import pytest
from django.core.management import CommandError, call_command
from django.urls import reverse

pytestmark = pytest.mark.django_db

PASSWORD = "correct horse battery staple"


@pytest.fixture
def admin(django_user_model):
    return django_user_model.objects.create_user("clinic", password=PASSWORD, is_staff=True, is_superuser=True)


def login(client, password, ip="10.0.0.1"):
    return client.post(
        reverse("accounts:login"),
        {"username": "clinic", "password": password},
        REMOTE_ADDR=ip,
    )


def test_pages_require_login(client):
    response = client.get(reverse("core:system_check"))
    assert response.status_code == 302
    assert response.url.startswith(reverse("accounts:login"))


def test_health_stays_public(client):
    assert client.get(reverse("core:health")).status_code == 200


def test_login_page_renders(client):
    response = client.get(reverse("accounts:login"))
    assert response.status_code == 200
    assert b'name="csrfmiddlewaretoken"' in response.content


def test_correct_password_logs_in(client, admin):
    response = login(client, PASSWORD)
    assert response.status_code == 302
    assert client.get(reverse("core:system_check")).status_code == 200


def test_wrong_password_shows_error(client, admin):
    response = login(client, "nope")
    assert response.status_code == 200
    assert b"Wrong username or password" in response.content


def test_five_failures_lock_out_even_the_right_password(client, admin):
    for _ in range(5):
        login(client, "nope")
    response = login(client, PASSWORD)
    assert response.status_code == 429
    assert b"Too many wrong passwords" in response.content
    assert "_auth_user_id" not in client.session


def test_lockout_does_not_block_other_networks(client, admin):
    for _ in range(5):
        login(client, "nope", ip="10.0.0.1")
    response = login(client, PASSWORD, ip="10.0.0.2")
    assert response.status_code == 302


def test_logout_requires_post_and_ends_session(client, admin):
    client.force_login(admin)
    assert client.get(reverse("accounts:logout")).status_code == 405
    client.post(reverse("accounts:logout"))
    assert client.get(reverse("core:system_check")).status_code == 302


def test_session_expires_on_idle_and_browser_close(settings):
    assert settings.SESSION_SAVE_EVERY_REQUEST
    assert settings.SESSION_EXPIRE_AT_BROWSER_CLOSE
    assert settings.SESSION_COOKIE_AGE <= 60 * 60 * 12


def test_system_check_hidden_from_non_staff_outside_development(client, settings, django_user_model):
    settings.DEBUG = False
    client.force_login(django_user_model.objects.create_user("staffless", password=PASSWORD))
    assert client.get(reverse("core:system_check")).status_code == 404


def test_password_change(client, admin):
    client.force_login(admin)
    response = client.post(
        reverse("accounts:password_change"),
        {"old_password": PASSWORD, "new_password1": "a much longer new phrase", "new_password2": "a much longer new phrase"},
    )
    assert response.status_code == 302
    admin.refresh_from_db()
    assert admin.check_password("a much longer new phrase")


class TestEnsureAdmin:
    def test_refuses_without_password(self, monkeypatch):
        monkeypatch.setenv("DJANGO_ADMIN_USERNAME", "clinic")
        monkeypatch.delenv("DJANGO_ADMIN_PASSWORD", raising=False)
        with pytest.raises(CommandError):
            call_command("ensure_admin")

    def test_rejects_weak_password(self, monkeypatch):
        monkeypatch.setenv("DJANGO_ADMIN_USERNAME", "clinic")
        monkeypatch.setenv("DJANGO_ADMIN_PASSWORD", "12345")
        with pytest.raises(CommandError):
            call_command("ensure_admin")

    def test_creates_once(self, monkeypatch, django_user_model):
        monkeypatch.setenv("DJANGO_ADMIN_USERNAME", "clinic")
        monkeypatch.setenv("DJANGO_ADMIN_PASSWORD", PASSWORD)
        call_command("ensure_admin")
        call_command("ensure_admin")
        user = django_user_model.objects.get(username="clinic")
        assert user.is_superuser and user.check_password(PASSWORD)

    def test_every_deploy_can_run_it_after_the_password_is_removed(self, monkeypatch, django_user_model):
        django_user_model.objects.create_user("clinic", password=PASSWORD, is_staff=True)
        monkeypatch.delenv("DJANGO_ADMIN_USERNAME", raising=False)
        monkeypatch.delenv("DJANGO_ADMIN_PASSWORD", raising=False)
        call_command("ensure_admin")  # no error: an administrator exists
