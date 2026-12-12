"""Browser tests: a real Chromium clicks through the CRM at computer and phone size (PLAN_TO_SELL 2.3)."""

import os

import pytest

os.environ.setdefault("DJANGO_ALLOW_ASYNC_UNSAFE", "true")  # Playwright's sync API runs an event loop in the test thread

SIZES = {"computer": {"width": 1280, "height": 800}, "phone": {"width": 390, "height": 844}}


@pytest.fixture(params=list(SIZES))
def size(request):
    return request.param


@pytest.fixture
def browser_context_args(browser_context_args, size):
    return {**browser_context_args, "viewport": SIZES[size], "is_mobile": size == "phone", "has_touch": size == "phone"}


@pytest.fixture
def errors(page):
    """JavaScript errors on any page: every test ends with none."""
    found = []
    page.on("pageerror", lambda exc: found.append(str(exc)))
    page.on("console", lambda msg: found.append(msg.text) if msg.type == "error" else None)
    yield found
    assert not found, found


@pytest.fixture
def owner(django_user_model, live_server, page, errors):
    django_user_model.objects.create_superuser("owner", email="owner@example.com", password="e2e-only-pass-1")
    from django.urls import reverse

    page.goto(live_server.url + reverse("accounts:login"))
    page.fill("[name=username]", "owner")
    page.fill("[name=password]", "e2e-only-pass-1")
    page.press("[name=password]", "Enter")  # the language switch is the first form on the login page
    page.wait_for_url(lambda url: "/login" not in url)
    return page
