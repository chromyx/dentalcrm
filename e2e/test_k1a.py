"""K1a: an optional treatment plan on the Visits tab: create it, link the patient's two visits, see progress and only
the finished visit's money; phone and computer size, no sideways scroll. Synthetic data."""

from datetime import date
from decimal import Decimal

import pytest
from django.urls import reverse

from apps.people.models import Person
from apps.people.services import make_patient
from apps.visits import services
from apps.visits.models import TreatmentPlan, Visit, VisitItem


@pytest.mark.django_db(transaction=True)
def test_plan_on_the_visits_tab(owner, live_server):
    p = Person.objects.create(first_name="Zelinda", last_name="Sintetik")
    make_patient(p)
    for n, price in ((1, 600), (2, 400)):
        v = Visit.objects.create(person=p, number=n, status=Visit.Status.PROJECTED, date=date(2026, 3, 9 + n),
                                 currency="EUR")
        VisitItem.objects.create(visit=v, name="Implant", unit_price=Decimal(price))
    tab = live_server.url + reverse("people:detail", args=[p.pk]) + "?tab=visits"
    owner.goto(tab)
    owner.get_by_text("+ Treatment plan in phases").click()
    owner.fill("[name=title]", "Implants")
    owner.fill("[name=phases]", "Stage 1\nStage 2")
    owner.get_by_role("button", name="Save the plan").click()
    owner.wait_for_selector(".k1-plan")
    for i in range(2):  # Stage 1 ← Visit 1, Stage 2 ← Visit 2 (the first visit not yet in a phase is preselected)
        owner.locator(".k1-phase").nth(i).get_by_role("button", name="Link visit").click()
        owner.wait_for_selector(".k1-plan")
    plan = TreatmentPlan.objects.get()
    assert sorted(Visit.objects.filter(phase__plan=plan).values_list("number", flat=True)) == [1, 2]
    services.mark_done(Visit.objects.get(person=p, number=1))
    owner.goto(tab)
    card = owner.locator(".k1-plan").inner_text()
    assert "1 of 2 visits done" in card and "600" in card and ("1.000" in card or "1,000" in card)
    assert owner.evaluate("document.documentElement.scrollWidth-window.innerWidth") <= 1
    assert "+ New visit" in owner.locator("body").inner_text()  # the one-off visit stays one click away
    # K1a recheck: only the finished €600 is owed, the €400 shown apart as planned; "+ Phase" pressed twice adds one
    strip = owner.locator(".v-summary").inner_text()
    assert "Planned, not done yet" in strip and "400" in strip
    owner.fill("input[placeholder='New phase']", "Check-up")
    owner.get_by_role("button", name="+ Phase").dblclick()
    owner.wait_for_selector(".k1-plan")
    owner.goto(tab)
    assert list(plan.phases.values_list("title", flat=True)) == ["Stage 1", "Stage 2", "Check-up"]
