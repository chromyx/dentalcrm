"""P2a. Commercial terms requested by an operator, independent of clinic billing dates."""
from decimal import Decimal

from django import forms
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils.translation import gettext_lazy as _

from .models import ManagedClinic

PRICES = {"klinika": Decimal("39.00"), "pro": Decimal("79.00")}
MODULES = {
    "preventiva": _("Quotations"),
    "leads": _("Leads"),
    "campaigns": _("Campaigns"),
    "meta": "Meta",
    "travel": _("Travel"),
    "analytics": _("Analytics"),
}
NEEDS = {"campaigns": "leads", "meta": "leads"}


def effective(plan, overrides):
    """Core patient care is always available. Neither leads nor quotes requires the other."""
    if plan not in PRICES or not isinstance(overrides, dict) or any(
        key not in MODULES or type(value) is not bool for key, value in overrides.items()
    ):
        raise ValidationError(_("Invalid package."))
    enabled = {key for key in MODULES if overrides.get(key, plan == "pro")}
    for child, parent in NEEDS.items():
        if child in enabled and parent not in enabled:
            raise ValidationError(_("%(child)s requires %(parent)s."),
                                  params={"child": MODULES[child], "parent": MODULES[parent]})
    return enabled


class PackageForm(forms.Form):
    plan = forms.ChoiceField(label=_("Requested plan"), choices=[("klinika", "Klinika · €39"), ("pro", "Pro · €79")])
    price = forms.DecimalField(label=_("Manual monthly price in EUR"), decimal_places=2, max_digits=8,
                               min_value=Decimal("0"), required=False)
    version = forms.IntegerField(widget=forms.HiddenInput, min_value=0)

    def __init__(self, *args, clinic, **kwargs):
        super().__init__(*args, **kwargs)
        self.initial.update(plan=clinic.plan, price=clinic.monthly_price_eur, version=clinic.config_version)
        for key, label in MODULES.items():
            choices = [("", _("Plan default")), ("on", _("Enabled")), ("off", _("Disabled"))]
            self.fields[key] = forms.ChoiceField(label=label, choices=choices, required=False)
            if key in clinic.module_overrides:
                self.initial[key] = "on" if clinic.module_overrides[key] else "off"

    def clean(self):
        data = super().clean()
        if self.errors:
            return data
        data["overrides"] = {key: data[key] == "on" for key in MODULES if data[key]}
        data["enabled"] = effective(data["plan"], data["overrides"])
        return data


@transaction.atomic
def save_request(pk, plan, overrides, price, version):
    effective(plan, overrides)
    price = PackageForm.base_fields["price"].clean(price)
    clinic = ManagedClinic.objects.select_for_update().get(pk=pk, archived_at=None)
    if (clinic.plan, clinic.module_overrides, clinic.monthly_price_eur) == (plan, overrides, price):
        return clinic
    if clinic.config_version != version:
        raise ValidationError(_("The package changed. Review it again."))
    clinic.plan, clinic.module_overrides, clinic.monthly_price_eur = plan, overrides, price
    clinic.config_version += 1
    clinic.save(update_fields=["plan", "module_overrides", "monthly_price_eur", "config_version"])
    return clinic
