"""F1b in a real Chromium, at computer and phone size: Money tab → + Payment posts only what was checked (Codex's
review of 13 Dec 2026: €700 checked against a €600 visit, then edited to €7,000 before Save). Synthetic data."""

from decimal import Decimal

import pytest
from django.urls import reverse


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("changed", [False, True])
def test_save_posts_only_the_checked_payment(owner, live_server, size, changed):
    from apps.core.models import ExchangeRate
    from apps.finance.models import Payment
    from apps.people.models import Person
    from apps.visits.models import Visit, VisitItem

    ExchangeRate.objects.create(all_per_eur=Decimal("100"))
    person = Person.objects.create(first_name="Arta", last_name="Prova")
    visit = Visit.objects.create(person=person, status=Visit.Status.DONE, pricing=Visit.Pricing.CONFIRMED, currency="EUR")
    VisitItem.objects.create(visit=visit, name="Trajtim", unit_price=Decimal("600"))
    page = owner
    page.set_default_timeout(5000)
    page.goto(live_server.url + reverse("finance:payment_create", args=[person.pk]))
    page.fill("[name=amount]", "700")
    page.select_option("[name=currency]", "EUR")
    page.select_option("[name=method]", "cash")
    page.select_option("[name=visit]", str(visit.pk))
    page.click("form.card button[type=submit]")
    page.wait_for_selector("button[name=confirm]")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert not Payment.objects.exists()
    if changed:
        page.fill("[name=amount]", "7000")
        page.click("button[name=confirm]")
        page.wait_for_selector("text=Something changed after the check")
        assert not Payment.objects.exists()
        assert page.locator("button[name=confirm]").is_visible()  # the fresh check, ready to save the new values
        page.click("button[name=confirm]")
        page.wait_for_url(lambda url: "tab=money" in url)
        assert Payment.objects.get().amount == Decimal("7000")
    else:
        page.click("button[name=confirm]")
        page.wait_for_url(lambda url: "tab=money" in url)
        assert Payment.objects.get().applied_amount == Decimal("600")
