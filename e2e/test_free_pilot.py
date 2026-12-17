"""The operator makes a clinic free until a date, then asks it to pay now (grace starts at once): SQ, IT and EN."""

import os
from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone, translation
from playwright.sync_api import expect

from apps.core import control
from apps.core.subscription import state
from apps.core.tests.test_control import KEY
from apps.core.tests.test_p2f import ONLINE_HOST, clean_settings, network, operator  # noqa: F401

WORDS = {"sq": ("Falas deri më", "Duhet të paguajë: tolerancë"), "it": ("Gratis fino al", "Deve pagare: tolleranza"),
         "en": ("Free until", "Must pay: grace until")}


@pytest.mark.parametrize("lang", list(WORDS))
def test_free_then_must_pay_now(live_server, page, errors, client, settings, network, operator, size, lang, monkeypatch):
    real = control._call

    def call(*args, **kwargs):  # the simulated copy answers in this very process: keep the panel's own language
        own = translation.get_language()
        try:
            return real(*args, **kwargs)
        finally:
            translation.activate(own)

    monkeypatch.setattr(control, "_call", call)
    today = timezone.localdate()
    control.add_clinic("Smile", ONLINE_HOST, KEY, "pro")
    control.add_clinic("Denta", "https://denta.kartela.al", "d" * 43, "klinika")
    key = settings.SESSION_COOKIE_NAME
    page.context.add_cookies([dict(name=key, value=client.cookies[key].value, url=live_server.url),
                              dict(name=settings.LANGUAGE_COOKIE_NAME, value=lang, url=live_server.url)])
    page.goto(live_server.url + reverse("core:clinics"))
    card = page.locator("section.card", has=page.locator("h2", has_text="Smile"))
    other = page.locator("section.card", has=page.locator("h2", has_text="Denta"))
    expect(card.locator("[data-billing=open]")).to_be_visible()
    expect(other.locator("[data-billing=unknown]")).to_be_visible()

    free = card.locator("form", has=page.locator("[value=free]"))
    free.locator("[name=free_until]").fill(str(today + timedelta(days=30)))
    free.locator("button").click()
    expect(card.locator("[data-billing=trial]")).to_contain_text(WORDS[lang][0])
    assert state() == ("trial", today + timedelta(days=30))

    card.locator(".ops-pay summary").click()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
    if os.environ.get("SHOTS"):
        card.screenshot(path=f"{os.environ['SHOTS']}/payment-{lang}-{size}.png")
    due = card.locator("form", has=page.locator("[value=due]"))
    due.locator("button").click()  # not ticked: the browser itself holds it back
    assert state()[0] == "trial"
    due.locator("[name=confirm]").check()
    due.locator("button").click()
    expect(card.locator("[data-billing=grace]")).to_contain_text(WORDS[lang][1])
    assert state()[0] == "grace"

    page.goto(live_server.url + reverse("core:clinic_new"))
    page.locator("[name=free_pilot]").check()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
