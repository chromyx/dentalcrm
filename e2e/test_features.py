"""Step 02 in a real Chromium, SQ, IT and EN at computer and phone size: the Owner switches Leads off and on again."""

import os

import pytest
from django.urls import reverse
from playwright.sync_api import expect

from test_plans import _links, _patient, _plan

WORDS = {  # title, "also off because it needs Leads", the 403 page
    "sq": ("Funksionet", "Fiket edhe kjo, sepse kërkon Leadet", "Fikur nga klinika"),
    "it": ("Funzioni", "Si disattiva anche questa", "Disattivato dalla clinica"),
    "en": ("Features", "Also off, because it needs Leads", "Switched off by the clinic"),
}


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("lang", list(WORDS))
def test_switch_leads_off_and_on(owner, live_server, size, settings, lang):
    from apps.people.models import Lead, Person

    settings.KARTELA_PLAN, settings.KARTELA_CONFIG_VERSION = "", 0
    page, (title, also_off, refused) = owner, WORDS[lang]
    page.context.add_cookies([dict(name=settings.LANGUAGE_COOKIE_NAME, value=lang, url=live_server.url)])
    _patient()
    Lead.objects.create(person=Person.objects.create(first_name="Lea", last_name="Sintetike"))
    _plan("klinika", preventiva=True, leads=True, meta=True, campaigns=True)  # Travel is not in this package
    url = live_server.url + reverse("core:features")

    def shot(name):
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"), name
        if os.environ.get("SHOTS"):
            page.screenshot(path=f"{os.environ['SHOTS']}/features-{name}-{lang}-{size}.png", full_page=True)

    page.goto(live_server.url + reverse("core:settings"))
    page.locator(f'.settings-tiles a[href="{reverse("core:features")}"]').click()
    expect(page.locator("h1")).to_have_text(title)
    expect(page.locator("[value=travel]")).to_be_disabled()
    shot("page")
    page.locator("label.feature", has=page.locator("[value=leads]")).click()
    page.locator("form.features button").click()
    expect(page.locator("#go-off .feature")).to_have_count(3)
    expect(page.locator("#go-off")).to_contain_text(also_off)
    shot("review")
    page.locator("[name=confirm]").click()
    expect(page.locator("[value=leads]")).not_to_be_checked()
    expect(page.locator("[value=campaigns]")).not_to_be_checked()
    expect(page.locator("[value=preventiva]")).to_be_checked()
    page.goto(live_server.url + reverse("core:home"))
    assert _links(page, "people:lead_board") == _links(page, "people:lead_list") == _links(page, "marketing:campaigns") == 0
    answer = page.request.get(live_server.url + reverse("people:lead_board"))
    assert answer.status == 403 and refused in answer.text()

    page.goto(url)  # only Campaigns: Leads comes with it, Meta stays off
    page.locator("label.feature", has=page.locator("[value=campaigns]")).click()
    page.locator("form.features button").click()
    expect(page.locator("#go-on .feature")).to_have_count(2)
    shot("review-on")
    page.locator("[name=confirm]").click()
    expect(page.locator("[value=leads]")).to_be_checked()
    expect(page.locator("[value=meta]")).not_to_be_checked()
    page.goto(live_server.url + reverse("people:lead_list"))
    expect(page.locator("main")).to_contain_text("Sintetike")
