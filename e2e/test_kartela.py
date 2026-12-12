from pathlib import Path

import pytest
from django.urls import reverse


def test_idea_guide(page, size, errors):
    page.goto((Path(__file__).resolve().parents[1] / "docs/kartela/Idete.html").as_uri())
    assert page.locator("details:visible").count() == 18
    assert page.locator("header img").evaluate("el => el.naturalWidth") > 0
    page.get_by_role("button", name="Për pilot").click()
    assert page.locator("details:visible").count() == 8
    page.locator("input").fill("orar")
    assert page.locator("details:visible").count() >= 1
    page.locator("summary:visible").first.click()
    assert page.locator("details[open]:visible").count() == 1
    page.locator("input").fill("devpos")
    assert page.locator("details:visible").count() == 0
    page.get_by_role("button", name="Më vonë").click()
    assert page.locator("details:visible").count() == 1
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


@pytest.mark.django_db(transaction=True)
def test_operator_requests_package(page, size, settings, django_user_model, live_server, monkeypatch):
    from apps.core import control

    user = django_user_model.objects.create_user("operator", password="test-operator-only")
    settings.KARTELA_OPERATOR_ID = user.pk
    settings.KARTELA_OPERATOR = True
    clinic = control.add_clinic("Example", "https://example.org", "fake", "klinika")
    monkeypatch.setattr(control, "overview", lambda: [(clinic, {"error": "offline"})])
    page.goto(live_server.url + reverse("core:clinic_package", args=[clinic.pk]))
    page.fill("[name=username]", "operator")
    page.fill("[name=password]", "test-operator-only")
    page.press("[name=password]", "Enter")
    page.select_option("[name=preventiva]", "on")
    page.fill("[name=price]", "49")
    page.click("button[type=submit]")
    assert "49" in page.locator("h2").inner_text()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.click("[name=confirm]")
    page.wait_for_url(live_server.url + reverse("core:clinics"))
    clinic.refresh_from_db()
    assert clinic.module_overrides == {"preventiva": True} and clinic.requested_price == 49
