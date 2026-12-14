"""F3a: What is owed fits a phone and a computer; totals first, the sources only when opened. Synthetic data."""

from datetime import date
from decimal import Decimal

import pytest
from django.urls import reverse

from apps.finance import ledger
from apps.finance.tests.test_f2b import doc, work
from apps.people.models import Person


@pytest.mark.django_db(transaction=True)
def test_what_is_owed(owner, live_server):
    a, b = doc("Sint A"), doc("Sint B")
    p = Person.objects.create(first_name="Pa", last_name="Sintetik", referral_pct=Decimal(10))
    work(p, b, 10, day=date(2026, 1, 5))
    ledger.post(p, Decimal(1000), "EUR", visit=work(p, a, 1000), date=date(2026, 3, 10))
    assert owner.goto(live_server.url + reverse("finance:obligations") + "?period=all").ok
    assert "100" in owner.locator("td.num strong").first.inner_text()
    source = owner.locator("section.card details p").first
    assert not source.is_visible()
    owner.locator("section.card details summary").first.click()
    assert source.is_visible() and "Pa" in source.inner_text()
    assert owner.evaluate("document.documentElement.scrollWidth-window.innerWidth") <= 1
