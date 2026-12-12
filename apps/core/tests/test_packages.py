from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.urls import reverse

from apps.core import control, plans
from apps.core.models import ManagedClinic, Subscription


def test_defaults_and_dependencies():
    assert plans.effective("klinika", {}) == set()
    assert plans.effective("klinika", {"preventiva": True}) == {"preventiva"}
    assert plans.effective("pro", {}) == set(plans.MODULES)
    for invalid in ({"campaigns": True}, {"meta": True}, {"leads": 1}, {"other": False}):
        with pytest.raises(ValidationError):
            plans.effective("klinika", invalid)


@pytest.mark.parametrize("price", ["-1", "nan", "1.005", "1000000"])
def test_invalid_price(price):
    form = plans.PackageForm({"plan": "pro", "version": "1", "price": price}, clinic=ManagedClinic())
    assert "price" in form.errors


def test_new_clinic_package(tmp_path):
    for plan in ("klinika", "pro"):
        call_command("new_clinic", plan, plan=plan, folder=str(tmp_path))
        lines = (tmp_path / f"{plan}.env").read_text().splitlines()
        assert f"KARTELA_PLAN={plan}" in lines and "KARTELA_CONFIG_VERSION=1" in lines


@pytest.mark.django_db
def test_package_lifecycle(client, settings, django_user_model, monkeypatch):
    user = django_user_model.objects.create_user("operator")
    settings.KARTELA_OPERATOR_ID = user.pk
    settings.KARTELA_OPERATOR = True
    client.force_login(user)
    a = control.add_clinic("Alpha", "https://alpha.example.org", "a", "klinika")
    b = control.add_clinic("Beta", "https://beta.example.org", "b", "pro")
    page = reverse("core:clinic_package", args=[a.pk])
    other = reverse("core:clinic_package", args=[b.pk])
    assert client.get(page).status_code == 200
    assert a.requested_price == 39 and b.requested_price == 79

    def preview(**fields):
        response = client.post(page, {"version": a.config_version, **fields})
        assert response.status_code == 200
        return response.context

    def confirm(token):
        assert client.post(page, {"confirm": token}).status_code == 302
        a.refresh_from_db()

    assert preview(plan="klinika", campaigns="on")["form"].errors
    quote = preview(plan="klinika", preventiva="on", price="49")
    stale = preview(plan="pro")["token"]
    assert quote["price"] == 49 and len(quote["enabled"]) == 1
    a.refresh_from_db()
    assert a.config_version == 1
    client.post(other, {"confirm": quote["token"]})
    confirm(quote["token"])
    confirm(quote["token"])
    confirm(stale)
    assert a.config_version == 2 and a.requested_price == 49 and a.module_overrides == {"preventiva": True}
    monkeypatch.setattr(control, "_call", lambda *args: {"plan": "klinika", "config_version": 2})
    assert not control.fetch(a)["applied"]
    confirm(preview(plan="pro", price="0")["token"])
    assert a.requested_price == Decimal("0.00")
    reset = preview(plan="klinika", price="49", preventiva="on", reset="1")
    assert len(reset["removed"]) == len(plans.MODULES)
    confirm(reset["token"])
    assert a.requested_price == 39 and a.module_overrides == {} and a.config_version == 4
    b.refresh_from_db()
    assert b.config_version == 1 and b.requested_price == 79
    assert not Subscription.objects.exists()
    client.force_login(django_user_model.objects.create_superuser("owner", password="test"))
    assert client.post(page, {"confirm": stale}).status_code == 404
