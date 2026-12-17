"""Exercise the operator controls with a synthetic clinic and simulated status responses."""

import pytest
from django.urls import reverse
from django.utils import timezone
from playwright.sync_api import expect


@pytest.mark.django_db(transaction=True)
def test_operator_confirms_installation_and_sees_changed_identity(
        live_server, page, settings, django_user_model, monkeypatch):
    from apps.core import control

    operator = django_user_model.objects.create_user("operator", password="e2e-only-pass-1")
    settings.KARTELA_OPERATOR = True
    settings.KARTELA_OPERATOR_ID = operator.pk
    clinic = control.add_clinic("Smile", "https://smile.example.test", "synthetic-control-key", "klinika")
    clinic.acknowledged_version = clinic.config_version
    clinic.save()
    status = {
        "clinic": clinic.name, "installation_id": "a" * 32, "trial_until": None,
        "billing_state": "paid", "plan": clinic.plan, "config_version": clinic.config_version,
        "checks": [{"name": "Backups", "ok": True}, {"name": "Restore test", "ok": True}],
    }

    def report(copy, path):
        assert copy.pk == clinic.pk and path == "/kartela/status/"
        return {**status, "now": timezone.now().isoformat()}

    monkeypatch.setattr(control, "_call", report)
    page.goto(live_server.url + reverse("accounts:login"))
    page.fill("[name=username]", operator.username)
    page.fill("[name=password]", "e2e-only-pass-1")
    page.press("[name=password]", "Enter")
    page.get_by_role("link", name="What is still missing").click()
    stage = page.locator("h2 .pill")
    expect(stage).to_have_text("Registered")
    page.get_by_role("button", name="mark as provisioned").click()
    expect(stage).to_have_text("Provisioned")
    page.get_by_role("button", name="confirm the installation").click()
    expect(stage).to_have_text("Verified")
    owner = control.owner_reference("owner", "synthetic-control-key")
    status.update(owner_logins={owner: timezone.now().isoformat()}, last_backup=timezone.now().isoformat())
    page.reload()
    expect(stage).to_have_text("Verified")
    status["worker_seen"] = timezone.now().isoformat()
    page.reload()
    expect(stage).to_have_text("Ready")
    status["installation_id"] = "b" * 32
    page.reload()
    expect(stage).to_have_text("Provisioned")
    expect(page.get_by_text("Another installation answers at this address.")).to_be_visible()
    clinic.refresh_from_db()
    assert clinic.installation_id == "a" * 32
