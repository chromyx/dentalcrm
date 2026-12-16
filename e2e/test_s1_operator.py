"""S1 operator flow in Chromium with a synthetic clinic and simulated copy."""
from django.urls import reverse
from playwright.sync_api import expect

from apps.core.tests.test_p2f import clean_settings, network, operator  # noqa: F401
from apps.core.tests.test_s1_onboarding import smile, _owner_logs_in_and_backup_runs  # noqa: F401


def test_operator_readiness(live_server, page, errors, client, settings, smile, network):
    key = settings.SESSION_COOKIE_NAME
    page.context.add_cookies([dict(name=key, value=client.cookies[key].value, url=live_server.url)])
    page.goto(live_server.url + reverse("core:clinic_steps", args=[smile.pk]))
    stage = page.locator("h2 .pill").first
    expect(stage).to_have_text("Registered")
    for action, label in [("clinic_provisioned", "Provisioned"), ("clinic_identity", "Verified")]:
        path = reverse("core:" + action, args=[smile.pk])
        page.locator(f'form[action="{path}"] button').click()
        expect(stage).to_have_text(label)
    _owner_logs_in_and_backup_runs()
    page.reload()
    expect(stage).to_have_text("Ready")
    page.goto(live_server.url + reverse("core:clinics"))
    panel = page.locator("[data-pilot-workload]")
    panel.locator("summary").click()
    expect(panel).to_contain_text("Appointments in the next 7 days · 0")
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    page.goto(live_server.url + reverse("core:clinic_steps", args=[smile.pk]))
    network["online"] = False
    page.reload()
    expect(stage).to_have_text("Provisioned")

