"""Security checks across the whole app (spec §21)."""

import pytest
from django.conf import settings
from django.urls import URLPattern, URLResolver, get_resolver, reverse

pytestmark = pytest.mark.django_db

PUBLIC = {"accounts:login", "core:health", "core:manifest", "set_language", "core:app_icon",
          "core:clinic_logo", "gcal:feed",  # the logo is branding shown on the login page; the feed's secret link is its key
          # the paper files reader: a Bearer reader key instead of a login, "not found" without it (test_paper_reader_key)
          "documents:reader_status", "documents:reader_batch", "documents:reader_results",
          # what a Klinika receipt's QR opens: its long random link is the key (owner, 2026-12-09; test_clinic)
          "clinic:public_receipt", "patient_quotation",
          # Kartela's control calls: KARTELA_CONTROL_KEY as a Bearer key, "not found" without it (test_control)
          "core:control_status", "core:control_paid_until", "core:control_package", "core:control_support",
          # A1: Kartela support's one-use link is its key, "not found" without it (test_support)
          "core:support_enter",
          # "Forgot password?" and the e-mail confirmation link: the one-time signed link is the key (test_recovery)
          "accounts:password_reset", "accounts:password_reset_done", "accounts:password_reset_confirm",
          "accounts:password_reset_complete", "accounts:email_confirm"}
DUMMY = {"pk": 1, "person_pk": 1, "version_pk": 1, "line_pk": 1, "visit_pk": 1, "n": 1, "size": 192, "slug": "patients", "token": "x", "name": "x.pdf", "uidb64": "x"}


def all_named_urls(resolver=None, namespace=""):
    """Every named page in the app, with sample values for its parameters."""
    resolver = resolver or get_resolver()
    for entry in resolver.url_patterns:
        if isinstance(entry, URLResolver):
            ns = f"{namespace}{entry.namespace}:" if entry.namespace else namespace
            if entry.app_name == "admin":
                continue
            yield from all_named_urls(entry, ns)
        elif isinstance(entry, URLPattern) and entry.name:
            name = f"{namespace}{entry.name}"
            params = entry.pattern.regex.groupindex.keys()
            yield name, reverse(name, kwargs={k: DUMMY[k] for k in params})


def test_every_page_requires_login_except_the_public_ones(client):
    checked = 0
    for name, url in all_named_urls():
        if name == "clinic:whatsapp_webhook":
            # A provider callback has no user session. Missing credentials must never succeed.
            assert client.get(url).status_code in (403, 404)
            assert client.post(url).status_code in (403, 404)
            continue
        if name in PUBLIC:
            continue
        for method in (client.get, client.post):
            response = method(url)
            assert response.status_code == 302 and response.url.startswith(reverse("accounts:login")), (name, method, response.status_code)
        checked += 1
    assert checked > 40  # the whole app was really walked


def test_admin_requires_login(client):
    response = client.get("/" + settings.ADMIN_URL)
    assert response.status_code == 302 and "login" in response.url


def test_private_files_have_no_public_address(client, django_user_model):
    from django.core.files.base import ContentFile

    from apps.people.models import Person

    person = Person.objects.create(first_name="A")
    person.photo.save("p.jpg", ContentFile(b"\xff\xd8\xff"), save=True)
    for user in (None, django_user_model.objects.create_user("clinic", password="x" * 12)):
        if user:
            client.force_login(user)
        response = client.get("/" + person.photo.name)
        assert response.status_code in (302, 404)  # never the file itself


def test_security_headers(client, django_user_model):
    client.force_login(django_user_model.objects.create_user("clinic", password="x" * 12))
    response = client.get(reverse("core:home"))
    csp = response["Content-Security-Policy"]
    assert "frame-ancestors 'none'" in csp and "object-src 'none'" in csp and "default-src 'self'" in csp
    assert "camera=(self)" in response["Permissions-Policy"]
    assert response["X-Frame-Options"] == "DENY" and response["X-Content-Type-Options"] == "nosniff"
    assert "no-store" in response["Cache-Control"]  # patient pages are never cached


def test_error_pages_show_no_technical_details(client, settings):
    settings.DEBUG = False
    response = client.get("/accounts/login/does-not-exist/")
    assert response.status_code in (302, 404)
    from django.test import RequestFactory

    from apps.core.views import error_404, error_500
    request = RequestFactory().get("/x")
    body = error_404(request).content.decode() + error_500(request).content.decode()
    assert "Traceback" not in body and "SECRET" not in body and "Page not found" in body


def test_production_settings_are_safe(monkeypatch):
    """Load the production settings module and check the important switches."""
    import importlib

    monkeypatch.setenv("DJANGO_DEBUG", "true")  # even if someone sets DEBUG by mistake, prod forces it off
    prod = importlib.import_module("config.settings.prod")
    prod = importlib.reload(prod)
    assert prod.DEBUG is False
    assert prod.SESSION_COOKIE_SECURE and prod.CSRF_COOKIE_SECURE and prod.SECURE_SSL_REDIRECT
    assert prod.SECURE_HSTS_SECONDS >= 60 * 60 * 24 * 30
    assert prod.SESSION_COOKIE_HTTPONLY and prod.X_FRAME_OPTIONS == "DENY"
    assert prod.SECURE_REDIRECT_EXEMPT == [r"^health/$"]  # only Railway's deploy check may use plain HTTP


def test_sentry_scrubs_patient_data():
    """If error monitoring is switched on, request bodies, cookies, users and variables are removed before sending."""
    import os

    os.environ["SENTRY_DSN"] = ""
    source = (settings.BASE_DIR / "config" / "settings" / "base.py").read_text(encoding="utf-8")
    assert "send_default_pii=False" in source and 'frame.pop("vars"' in source and 'event.pop("user"' in source


@pytest.mark.parametrize(("hosts", "values", "expected"), [
    ("dentalcrm.2.28.204.105.sslip.io", {}, "True https://dentalcrm.2.28.204.105.sslip.io"),  # DREAM, nothing typed
    ("x.kartela.al", {}, "False "),
    ("dentalcrm.2.28.204.105.sslip.io", {"DREAM_PREVENTIV": "false"}, "False "),
    ("x.kartela.al", {"KARTELA_PUBLIC_ORIGIN": "https://x.kartela.al/"}, "False https://x.kartela.al"),
])
def test_variables_left_empty_in_coolify_keep_their_defaults(hosts, values, expected):
    import os
    import subprocess
    import sys

    env = {**os.environ, "DJANGO_ALLOWED_HOSTS": hosts, "DREAM_PREVENTIV": "", "KARTELA_PUBLIC_ORIGIN": "", **values}
    code = "from config.settings import base as b; print(b.DREAM_PREVENTIV, b.KARTELA_PUBLIC_ORIGIN)"
    shown = subprocess.run([sys.executable, "-c", code], env=env, cwd=settings.BASE_DIR, capture_output=True, text=True, check=True)
    assert shown.stdout.rstrip("\n") == expected


def test_coolify_compose_file_is_complete():
    """docker-compose.prod.yml (DEPLOY.md Phase 4): web + worker, every required secret asked for, health check."""
    text = (settings.BASE_DIR / "docker-compose.prod.yml").read_text(encoding="utf-8")
    for needed in ("DJANGO_SECRET_KEY: ${DJANGO_SECRET_KEY:?}", "DATABASE_URL: ${DATABASE_URL:?}", "REDIS_URL: ${REDIS_URL:?}",
                   "BACKUP_ENCRYPTION_KEY: ${BACKUP_ENCRYPTION_KEY:?}", "PRIVATE_STORAGE_BUCKET", "migrate --noinput",
                   "/health/", "celery -A config worker --beat", "config.settings.prod"):
        assert needed in text, needed
    # a variable typed in Coolify reaches the program only if the compose file lists it (2026-12-13: PAID_UNTIL,
    # EMAIL_URL, DEVELOPER_EMAIL and KARTELA_* were silently ignored before)
    from apps.core.management.commands.new_clinic import env_lines

    wanted = set(env_lines("x", "x.kartela.al", "o")) - {"DJANGO_SETTINGS_MODULE", "DJANGO_ADMIN_USERNAME", "DJANGO_ADMIN_PASSWORD"}
    wanted |= {"PAID_UNTIL", "PAID_GRACE_DAYS", "KARTELA_OPERATOR", "DEVELOPER_EMAIL", "DEFAULT_FROM_EMAIL", "DEMO_SITE", "DEMO_PASSWORD",
               "MESSAGES_LIVE", "WAITLIST_LIVE", "WHATSAPP_APP_SECRET", "WHATSAPP_VERIFY_TOKEN", "QUOTE_QR",  # ID1, ID3
               "KARTELA_PUBLIC_ORIGIN", "DREAM_PREVENTIV"}
    for name in wanted:
        assert f"  {name}: " in text, name
