"""F3b: on My money, doctor A reports part of what they owe B, B confirms it once; EN/IT/SQ at phone and computer
size, no sideways scroll, no patient on the page. Synthetic data."""

from datetime import date
from decimal import Decimal

import pytest
from django.conf import settings
from django.urls import reverse

from apps.finance import ledger
from apps.finance.models import DoctorPayout
from apps.finance.tests.test_f2b import doc, work
from apps.people.models import Person

WORDS = {"en": ("I paid this", "I received it"), "it": ("Ho pagato", "L'ho ricevuto"), "sq": ("E pagova", "E mora")}


@pytest.mark.parametrize("lang", list(WORDS))
@pytest.mark.django_db(transaction=True)
def test_report_and_confirm(owner, live_server, lang):
    a, b = doc("Sint A"), doc("Sint B")
    a.set_code("1234")
    a.save()
    b.set_code("5678")
    b.save()
    p = Person.objects.create(first_name="Zelinda", last_name="Sintetik", referral_pct=Decimal(10))
    work(p, b, 10, day=date(2026, 1, 5))
    ledger.post(p, Decimal(1000), "EUR", visit=work(p, a, 1000), date=date(2026, 3, 10))
    owner.context.add_cookies([dict(name=settings.LANGUAGE_COOKIE_NAME, value=lang, url=live_server.url)])
    mine = live_server.url + reverse("finance:mine")
    paid, received = WORDS[lang]

    def open_as(code):
        owner.goto(mine)
        if owner.locator("[name=code]").count() == 0:
            owner.locator("form:has(input[value=lock]) button").click()  # close the doctor open before
        owner.fill("[name=code]", code)
        owner.press("[name=code]", "Enter")
        owner.wait_for_selector("#between")

    open_as("1234")
    owner.locator("#between [name=amount]").fill("30")
    owner.get_by_role("button", name=paid).click()
    owner.wait_for_selector("#between .warn")
    between = owner.locator("#between").inner_text()
    assert "100" in between and "30" in between and "Zelinda" not in owner.locator("body").inner_text()
    assert owner.evaluate("document.documentElement.scrollWidth-window.innerWidth") <= 1
    assert not DoctorPayout.objects.exists()

    open_as("5678")
    owner.get_by_role("button", name=received).click()
    owner.wait_for_selector("#between")
    assert "70" in owner.locator("#between").inner_text()
    assert owner.evaluate("document.documentElement.scrollWidth-window.innerWidth") <= 1
    assert DoctorPayout.objects.get().amount == Decimal(30)
