"""P2 in a real Chromium, at computer and phone size: the plan decides which modules show and open. Synthetic data."""

import pytest
from django.urls import reverse


def _patient(first_name="Arta"):
    from apps.people.models import Person
    from apps.people.services import make_patient

    person = Person.objects.create(first_name=first_name, last_name="Prova")
    make_patient(person)
    return person


def _plan(name, **overrides):
    from apps.core.models import ClinicPackage

    row = ClinicPackage.objects.filter(pk=1).first() or ClinicPackage()
    row.plan, row.module_overrides, row.config_version = name, overrides, row.config_version + 1
    row.save()


def _links(page, url_name, *args):
    return page.locator(f'a[href^="{reverse(url_name, args=args)}"]').count()


@pytest.mark.django_db(transaction=True)
def test_klinika_then_pro(owner, live_server, size, settings):
    settings.KARTELA_PLAN, settings.KARTELA_CONFIG_VERSION = "", 0
    page, arta = owner, _patient()
    file = live_server.url + reverse("people:detail", args=[arta.pk])

    _plan("klinika")
    page.goto(file)
    assert page.locator('a[href*="tab=preventivs"]').count() == 0
    assert _links(page, "quotations:list") == _links(page, "people:lead_list") == _links(page, "people:lead_board") == 0
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    # the server answers "not in this plan" (asked through the page's own session, so no error shows in the console)
    for name in ("quotations:list", "people:lead_board", "marketing:campaigns"):
        assert page.request.get(live_server.url + reverse(name)).status == 403, name
    assert page.request.get(live_server.url + reverse("clinic:home")).status == 200

    _plan("klinika", preventiva=True)
    page.goto(file)
    assert page.locator('a[href*="tab=preventivs"]').count() >= 1 and _links(page, "people:lead_board") == 0

    _plan("pro")
    page.goto(live_server.url + reverse("core:home"))
    assert _links(page, "quotations:list") >= 1 and _links(page, "people:lead_list") + _links(page, "people:lead_board") >= 1
    assert page.request.get(live_server.url + reverse("people:lead_board")).status == 200
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


@pytest.mark.django_db(transaction=True)
def test_a_copy_without_a_plan_looks_as_before(owner, live_server, size, settings):
    settings.KARTELA_PLAN, settings.KARTELA_CONFIG_VERSION = "", 0
    page, arta = owner, _patient("Besa")
    page.goto(live_server.url + reverse("people:detail", args=[arta.pk]))
    assert page.locator('a[href*="tab=preventivs"]').count() >= 1 and _links(page, "quotations:list") >= 1
    page.goto(live_server.url + reverse("core:data"))
    assert page.locator("form#leads").count() == 1 and page.locator('a[href="?download=all"]').count() == 1
