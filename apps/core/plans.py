"""P2a. Commercial terms requested by an operator, independent of clinic billing dates.
P2b. The clinic's copy receives a versioned package (receipt only) and the operator records a matching acknowledgement.
Receipt is not enforcement: no module is switched on or off here; module gating is the next step."""
import json
from datetime import timedelta
from decimal import Decimal

from django import forms
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone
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
NEEDS = {"campaigns": "leads", "meta": "leads", "quote_followups": "preventiva"}  # the last one: A3, modules.OWN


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
    clinic.package_requested_at, clinic.sync_attempts = timezone.now(), 0  # P2f: a new version is tried at once
    clinic.save(update_fields=["plan", "module_overrides", "monthly_price_eur", "config_version",
                               "package_requested_at", "sync_attempts"])
    return clinic


# ---- P2b, every clinic's copy: receive the package -------------------------------------------------------------

MAX_VERSION = 2**31 - 1  # PositiveIntegerField


class Refused(Exception):
    """An older version, or a different package under a version already held. `held` is what this copy keeps."""

    def __init__(self, reason, held):
        super().__init__(reason)
        self.reason, self.held = reason, held


def held():
    """The package this copy holds: the one received, else KARTELA_PLAN / KARTELA_CONFIG_VERSION from the settings."""
    from .models import ClinicPackage

    return _package(ClinicPackage.objects.filter(pk=1).first())


def _package(row):
    from django.conf import settings

    if row and row.config_version:
        return {"plan": row.plan, "config_version": row.config_version,
                "module_overrides": row.module_overrides, "monthly_price_eur": row.monthly_price_eur}
    return {"plan": settings.KARTELA_PLAN, "config_version": settings.KARTELA_CONFIG_VERSION,
            "module_overrides": {}, "monthly_price_eur": None}


def as_json(package):
    price = package["monthly_price_eur"]
    return {**package, "monthly_price_eur": str(price) if price is not None else None}


def parse(data):
    """The package in the operator's POST, checked like the operator's own form. Raises ValidationError."""
    try:
        version = int(data.get("config_version", ""))
        overrides = json.loads(data.get("module_overrides") or "{}")
    except (TypeError, ValueError):
        raise ValidationError(_("Invalid package."))
    if not 1 <= version <= MAX_VERSION:
        raise ValidationError(_("Invalid package."))
    plan = data.get("plan", "")
    effective(plan, overrides)
    price = PackageForm.base_fields["price"].clean(data.get("monthly_price_eur", ""))
    return {"plan": plan, "config_version": version, "module_overrides": overrides, "monthly_price_eur": price}


def _same(a, b):
    return (a["plan"], a["module_overrides"], a["monthly_price_eur"]) == (b["plan"], b["module_overrides"], b["monthly_price_eur"])


def receive(package):
    """("stored" | "unchanged", what this copy now holds). A newer version is stored; the same version with the same
    content answers "unchanged" (a retry); an older version or a different content under the same version is Refused.
    Subscription (paid-until) is never touched."""
    try:
        return _receive(package)
    except IntegrityError:  # another first delivery inserted the row meanwhile: compare again, now under its lock
        return _receive(package)


def _note_module_changes(row, before, after):
    """P2f: remember when each module went off and came back on (modules.missed reads it). Also for ClinicModules."""
    moment = timezone.now().isoformat()
    changes = dict(row.module_changes or {})
    for name in before - after:
        changes[name] = {"off_at": moment}
    for name in after - before:
        if "off_at" in changes.get(name, {}):
            changes[name] = {**changes[name], "on_at": moment}
    row.module_changes = changes


def _locked_row():
    from .models import ClinicPackage

    return ClinicPackage.objects.select_for_update().filter(pk=1).first()


@transaction.atomic
def _receive(package):
    from .models import ClinicPackage

    row = _locked_row()
    now = _package(row)
    if package["config_version"] < now["config_version"]:
        raise Refused("older", now)
    if package["config_version"] == now["config_version"]:
        if _same(package, now):
            return "unchanged", now
        raise Refused("conflict", now)
    new = row is None
    row = row or ClinicPackage()
    from . import modules

    _note_module_changes(row, modules.enabled_for(now), modules.enabled_for(package))
    row.plan, row.config_version = package["plan"], package["config_version"]
    row.module_overrides, row.monthly_price_eur = package["module_overrides"], package["monthly_price_eur"]
    row.received_at = timezone.now()
    # a new row is only ever inserted: a plain save() with pk 1 would UPDATE a row another delivery just inserted
    row.save(force_insert=new)
    return "stored", _package(ClinicPackage.objects.get(pk=1))


# ---- P2b, the operator's copy: send and record the acknowledgement ---------------------------------------------

def requested(clinic):
    return {"plan": clinic.plan, "config_version": clinic.config_version,
            "module_overrides": clinic.module_overrides, "monthly_price_eur": clinic.monthly_price_eur}


def acknowledges(answer, sent):
    """True only when the clinic's answer has every field, each of the exact type, and repeats the package sent.
    Strict types because Python equality is loose: True == 1 and {"leads": 1} == {"leads": True}."""
    if not isinstance(answer, dict) or not ACK_KEYS <= answer.keys() or answer["status"] not in ("stored", "unchanged"):
        return False
    plan, version, overrides, price = (answer[k] for k in ("plan", "config_version", "module_overrides",
                                                            "monthly_price_eur"))
    if (type(plan) is not str or type(version) is not int or type(overrides) is not dict
            or any(type(v) is not bool for v in overrides.values())
            or not (price is None or type(price) is str)):  # prices travel as text, never as float
        return False
    try:
        price = Decimal(price) if price is not None else None
        return (plan, version, overrides, price) == (sent["plan"], sent["config_version"], sent["module_overrides"],
                                                     sent["monthly_price_eur"])
    except ArithmeticError:  # "abc", sNaN
        return False


ACK_KEYS = {"status", "plan", "config_version", "module_overrides", "monthly_price_eur"}


def sync(pk):
    """Send the requested package to the clinic's copy (also the retry: the clinic answers "unchanged"). The
    acknowledgement is recorded only when it matches; no answer, a refusal or a mismatch raises ControlError and the
    package stays pending."""
    from . import control

    clinic = ManagedClinic.objects.get(pk=pk, archived_at=None)
    if not clinic.plan:
        raise control.ControlError("no package requested")
    sent = requested(clinic)
    try:
        if not acknowledges(control.push_package(clinic, sent), sent):
            raise control.ControlError("the answer does not match the package sent")
        with transaction.atomic():
            clinic = ManagedClinic.objects.select_for_update().get(pk=pk)
            if requested(clinic) != sent:
                raise control.ControlError("the package changed meanwhile, send it again")
            if clinic.acknowledged_version == sent["config_version"]:
                return clinic  # a repeated acknowledgement: nothing new, no second entry in the history
            clinic.acknowledged_version, clinic.acknowledged_at = sent["config_version"], timezone.now()
            clinic.last_sync_at, clinic.last_sync_error, clinic.sync_attempts = clinic.acknowledged_at, "", 0
            clinic.save(update_fields=["acknowledged_version", "acknowledged_at", "last_sync_at", "last_sync_error",
                                       "sync_attempts"])
    except control.ControlError as exc:
        _failed(pk, exc)
        raise
    return clinic


def _failed(pk, exc):
    """P2f: one more failed try, kept for the panel's warning and the retry's waiting time. No history entry: this is
    the platform's own bookkeeping, repeated every few minutes while a copy is offline."""
    from apps.audit import recorder

    with recorder.system(), transaction.atomic():
        clinic = ManagedClinic.objects.select_for_update().filter(pk=pk).first()
        if clinic is None:
            return
        clinic.last_sync_at, clinic.last_sync_error = timezone.now(), str(exc)[:300]
        clinic.sync_attempts += 1
        clinic.save(update_fields=["last_sync_at", "last_sync_error", "sync_attempts"])


# ---- P2f, the operator's copy: deliver by itself until the copy answers ----------------------------------------

def wait_minutes(attempts):
    """5, 10, 20, 40 … minutes after each failed try, at most 6 hours."""
    return min(5 * 2 ** max(attempts - 1, 0), 360)


def retry_pending(now=None):
    """Every few minutes on the platform: send each package (and trial date) that a clinic has not confirmed yet,
    waiting longer after each failure. A clinic that answers "unchanged" is only confirmed, never sent twice; the
    same version is never posted twice by the copy (plans.receive). Returns {"sent", "failed", "waiting"}."""
    from django.conf import settings

    from . import control

    result = {"sent": 0, "failed": 0, "waiting": 0}
    if not settings.KARTELA_OPERATOR:
        return result
    now = now or timezone.now()
    for clinic in ManagedClinic.objects.filter(archived_at=None).exclude(plan="", pilot_pending=False):
        if not (clinic.package_pending or clinic.trial_pending or clinic.pilot_pending):
            continue
        if clinic.sync_attempts and clinic.last_sync_at and \
                now - clinic.last_sync_at < timedelta(minutes=wait_minutes(clinic.sync_attempts)):
            result["waiting"] += 1
            continue
        try:
            if clinic.package_pending:
                sync(clinic.pk)
            if clinic.trial_pending:
                send_trial(clinic.pk)
            if clinic.pilot_pending:  # last: an older copy that does not know pilots still gets its package
                send_pilot(clinic.pk)
        except (control.ControlError, ManagedClinic.DoesNotExist):
            result["failed"] += 1
        else:
            result["sent"] += 1
    return result


def send_trial(pk):
    """Send a clinic's trial end; confirmed only when the copy repeats the same date."""
    from . import control

    clinic = ManagedClinic.objects.get(pk=pk, archived_at=None)
    sent = clinic.trial_until
    try:
        if control.push_trial(clinic, sent) != sent:
            raise control.ControlError("the copy reports another trial date")
    except control.ControlError as exc:
        _failed(pk, exc)
        raise
    with transaction.atomic():
        clinic = ManagedClinic.objects.select_for_update().get(pk=pk)
        if clinic.trial_pending and clinic.trial_until == sent:  # not if the date was changed meanwhile
            clinic.trial_pending, clinic.last_sync_error, clinic.sync_attempts = False, "", 0
            clinic.save(update_fields=["trial_pending", "last_sync_error", "sync_attempts"])
    return clinic


def send_pilot(pk):
    """Send a clinic's free pilot and review date; confirmed only when the copy repeats them."""
    from . import control

    clinic = ManagedClinic.objects.get(pk=pk, archived_at=None)
    sent = (clinic.free_pilot, clinic.pilot_review_on)
    if not sent[0]:
        raise control.ControlError("no free pilot to send")  # ending one is never sent by itself: end_pilot
    try:
        control.push_pilot(clinic, *sent)
    except control.ControlError as exc:
        _failed(pk, exc)
        raise
    with transaction.atomic():
        clinic = ManagedClinic.objects.select_for_update().get(pk=pk)
        if clinic.pilot_pending and (clinic.free_pilot, clinic.pilot_review_on) == sent:  # not if changed meanwhile
            clinic.pilot_pending, clinic.last_sync_error, clinic.sync_attempts = False, "", 0
            clinic.save(update_fields=["pilot_pending", "last_sync_error", "sync_attempts"])
    return clinic


def end_pilot(pk, paid_until=None, trial_until=None):
    """The free period changes on purpose: free until a date (trial_until), or charging from a paid-until date (a past
    one = must pay now). The pilot and any other trial date end in the same step, so an old date never frees or pauses
    the clinic by surprise. Only while the copy answers: without its confirmation nothing changes on the panel, and
    nothing is tried again by itself."""
    from . import control

    clinic = ManagedClinic.objects.get(pk=pk, archived_at=None)
    control.push_pilot(clinic, False, None, trial_until=trial_until, **({"paid_until": paid_until} if paid_until else {}))
    with transaction.atomic():
        clinic = ManagedClinic.objects.select_for_update().get(pk=pk)
        clinic.free_pilot, clinic.pilot_review_on, clinic.pilot_pending = False, None, False
        clinic.trial_until, clinic.trial_pending = trial_until, False
        clinic.save(update_fields=["free_pilot", "pilot_review_on", "pilot_pending", "trial_until", "trial_pending"])
    return clinic
