"""The operator makes a clinic a free pilot, its review date passes, then charging starts on purpose: SQ, IT and EN."""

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

WORDS = {"sq": ("Pilot falas", "asgjë nuk ndryshoi vetë"), "it": ("Pilota gratuito", "nulla è cambiato da solo"),
         "en": ("Free pilot", "nothing changed by itself")}


@pytest.mark.parametrize("lang", list(WORDS))
def test_free_pilot(live_server, page, errors, client, settings, network, operator, size, lang, monkeypatch):
    real = control._call

    def call(*args, **kwargs):  # the simulated copy answers in this very process: keep the panel's own language
        own = translation.get_language()
        try:
            return real(*args, **kwargs)
        finally:
            translation.activate(own)

    monkeypatch.setattr(control, "_call", call)
    today = timezone.localdate()
    smile = control.add_clinic("Smile", ONLINE_HOST, KEY, "pro")
    control.add_clinic("Denta", "https://denta.kartela.al", "d" * 43, "klinika")
    key = settings.SESSION_COOKIE_NAME
    page.context.add_cookies([dict(name=key, value=client.cookies[key].value, url=live_server.url),
                              dict(name=settings.LANGUAGE_COOKIE_NAME, value=lang, url=live_server.url)])
    page.goto(live_server.url + reverse("core:clinics"))
    card = page.locator("section.card", has=page.locator("h2", has_text="Smile"))
    other = page.locator("section.card", has=page.locator("h2", has_text="Denta"))
    expect(card.locator("[data-pilot=off]")).to_be_visible()
    card.locator("[name=pilot_review_on]").fill(str(today - timedelta(days=3)))
    card.locator("[data-pilot] form button").first.click()
    expect(card.locator("[data-pilot=on]")).to_contain_text(WORDS[lang][0])
    expect(card.locator("[data-pilot=on]")).to_contain_text(WORDS[lang][1])
    expect(other.locator("[data-pilot=off]")).to_be_visible()
    assert state()[0] == "pilot"
    card.locator("[data-pilot] summary").click()
    page.wait_for_load_state("load")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
    if os.environ.get("SHOTS"):
        card.screenshot(path=f"{os.environ['SHOTS']}/pilot-{lang}-{size}.png")
    end = card.locator("form", has=page.locator("[value=charge]"))
    end.locator("button").click()  # nothing filled in: the browser itself holds it back
    assert state()[0] == "pilot"
    end.locator("[name=paid_until]").fill(str(today + timedelta(days=30)))
    end.locator("[name=confirm]").check()
    end.locator("button").click()
    expect(card.locator("[data-pilot=off]")).to_be_visible()
    assert state() == ("paid", today + timedelta(days=30))
    page.goto(live_server.url + reverse("core:clinic_new"))
    page.locator("[name=free_pilot]").check()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
