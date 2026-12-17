"""P2f: a new clinic from the platform panel (Kartela clinics → New clinic).

The panel does what it can by itself: registers the clinic, makes and stores its control key (encrypted), records
the requested package (plan, modules, price) and trial, and delivers both by itself once the copy answers
(plans.retry_pending). What only a person can do (server, buckets, DNS, first login) is listed as manual steps.
Pressing "Create" again with the same short name never makes a second clinic: it opens the same one's steps."""

import secrets
from datetime import timedelta
from decimal import Decimal

from django import forms
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import URLValidator
from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.text import slugify
from django.utils.translation import gettext_lazy as _

from .models import ManagedClinic
from .plans import MODULES, PRICES, effective

LANGUAGES = [("sq", "Shqip"), ("it", "Italiano"), ("en", "English")]
CURRENCIES = [("ALL", "Lek (ALL)"), ("EUR", "Euro (EUR)"), ("USD", "Dollar (USD)")]


class NewClinicForm(forms.Form):
    name = forms.CharField(label=_("Clinic"), max_length=100)
    slug = forms.SlugField(label=_("Short name"), max_length=50)
    domain = forms.CharField(label=_("Address"), max_length=200, required=False)
    admin_username = forms.CharField(label=_("Clinic owner's login name"), max_length=150)
    admin_email = forms.EmailField(label=_("Clinic owner's e-mail"), required=False)
    contact = forms.CharField(label=_("Contact (phone or e-mail)"), max_length=200, required=False)
    language = forms.ChoiceField(label=_("Language"), choices=LANGUAGES)
    currency = forms.ChoiceField(label=_("Main currency"), choices=CURRENCIES)
    plan = forms.ChoiceField(label=_("Requested plan"), choices=[("klinika", "Klinika · €39"), ("pro", "Pro · €79")])
    price = forms.DecimalField(label=_("Manual monthly price in EUR"), decimal_places=2, max_digits=8,
                               min_value=Decimal("0"), required=False)
    free_pilot = forms.BooleanField(label=_("Free"), required=False,
                                    help_text=_("Nothing is charged. With no end date it stays free until you change it."))
    free_until = forms.DateField(label=_("Free until"), required=False,
                                 widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
                                 help_text=_("Optional. After this day the clinic must pay: a reminder, the grace days, then a pause."))
    control_key = forms.CharField(label=_("Control key"), required=False, widget=forms.PasswordInput,
                                  help_text=_("Empty = the panel makes one. Or paste KARTELA_CONTROL_KEY from new_clinic."))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        domain = settings.KARTELA_DOMAIN
        self.fields["slug"].help_text = _("e.g. smile: smile.%(domain)s, buckets smile-…") % {"domain": domain}
        self.fields["domain"].help_text = _("Empty = <short name>.%(domain)s, made by itself") % {"domain": domain}
        for key, label in MODULES.items():
            self.fields[f"module_{key}"] = forms.ChoiceField(
                label=label, required=False, choices=[("", _("Plan default")), ("on", _("Enabled")), ("off", _("Disabled"))])

    def clean_slug(self):
        return slugify(self.cleaned_data["slug"])

    def clean_control_key(self):
        key = self.cleaned_data["control_key"].strip()
        if key and len(key) < 32:
            raise ValidationError(_("A control key has at least 32 characters."))
        return key

    def clean(self):
        data = super().clean()
        if self.errors:
            return data
        if data["free_until"] and data["free_until"] < timezone.localdate():
            self.add_error("free_until", _("Choose a date that has not passed."))
            return data
        domain = (data["domain"].strip().lower() or f"{data['slug']}.{settings.KARTELA_DOMAIN}").removeprefix("https://").rstrip("/")
        url = f"https://{domain}"
        try:
            URLValidator(schemes=["https"])(url)
        except ValidationError:
            self.add_error("domain", _("Write an address such as crm.smileclinic.al."))
            return data
        if "/" in domain or "?" in domain or "@" in domain or "." not in domain:
            self.add_error("domain", _("Write an address such as crm.smileclinic.al."))
            return data
        data["url"] = url
        data["overrides"] = {key: data[f"module_{key}"] == "on" for key in MODULES if data[f"module_{key}"]}
        data["enabled"] = effective(data["plan"], data["overrides"])  # ValidationError on a broken dependency
        return data


def create(data):
    """(clinic, created). The same short name again: the clinic already made (same address), else ValidationError."""
    for _attempt in (1, 2):  # two presses at once: the second finds the first one's row
        existing = ManagedClinic.objects.filter(slug=data["slug"]).first()
        if existing:
            if existing.url != data["url"] or existing.archived_at:
                raise ValidationError(_("This short name is already used by another clinic."))
            return existing, False
        try:
            with transaction.atomic():
                return _new(data), True
        except IntegrityError:
            continue
    raise ValidationError(_("This short name is already used by another clinic."))


def _new(data):
    from .secrets import encrypt

    trial = data["free_until"]  # free until a date = a trial; free with no date = a pilot (owner, 2026-12-17: the same)
    free = data["free_pilot"] and not trial
    return ManagedClinic.objects.create(
        name=data["name"].strip(), url=data["url"], slug=data["slug"],
        token_encrypted=encrypt(data["control_key"] or secrets.token_urlsafe(32)),
        plan=data["plan"], module_overrides=data["overrides"], monthly_price_eur=data["price"],
        config_version=1, package_requested_at=timezone.now(), trial_until=trial, trial_pending=bool(trial),
        free_pilot=free, pilot_pending=free,
        language=data["language"], currency=data["currency"], admin_username=data["admin_username"].strip(),
        admin_email=data["admin_email"], contact=data["contact"].strip())


def steps(clinic, ready=None):
    """What the panel did by itself (done or still on its way) and what a person still has to do, in order: each
    manual step with True (done), False or None (the panel cannot see it), read from readiness() when given."""
    domain = clinic.url.removeprefix("https://")
    slug = clinic.slug or slugify(clinic.name)
    language = dict(LANGUAGES).get(clinic.language, clinic.language or "—")
    automatic = [
        (_("Registered on this panel, with its own control key (stored encrypted)"), True),
        (_("Package v%(v)s (%(plan)s, €%(price)s) delivered and confirmed by the clinic's copy")
         % {"v": clinic.config_version, "plan": clinic.get_plan_display(), "price": clinic.requested_price},
         not clinic.package_pending),
    ]
    if clinic.free_pilot or clinic.trial_until:
        automatic.append((_("Free with no end date, delivered to the copy") if clinic.free_pilot else
                          _("Free until %(d)s, delivered to the copy") % {"d": clinic.trial_until.strftime("%d.%m.%Y")},
                          not (clinic.pilot_pending or clinic.trial_pending)))
    ready = ready or {}
    installed = clinic.provisioned_at is not None
    manual = [(label, installed) for label in (
        _("On the computer: python manage.py new_clinic %(slug)s --domain %(domain)s --owner %(owner)s --plan %(plan)s")
        % {"slug": slug, "domain": domain, "owner": clinic.admin_username or "owner", "plan": clinic.plan},
        _("In clinics/%(slug)s.env replace KARTELA_CONTROL_KEY with the key below (the panel's key)") % {"slug": slug},
        _("Server, Cloudflare R2 and Backblaze B2 buckets, Coolify database and Redis: steps 1–4 of clinics/%(slug)s.md")
        % {"slug": slug},
        _("Coolify: paste the .env lines and deploy; DNS: %(domain)s → the server") % {"domain": domain},
        _("The server is installed: mark as provisioned"))]
    manual.append((_("First login: the owner runs ensure_admin as %(owner)s (password typed by the owner)")
                   % {"owner": clinic.admin_username or "owner"}, ready.get("owner_ok", False)))
    if clinic.currency or clinic.language:  # asked only by "New clinic"
        manual.append((_("Settings → Clinic details: main currency %(currency)s; the team picks %(language)s on the login page")
                       % {"currency": clinic.currency or "—", "language": language}, None))
    manual.append((_("Settings → System check all green, Backups → Back up now = OK"),
                   ready.get("checks_ok", False) and ready.get("backup_ok", False)))
    return {"automatic": automatic, "manual": manual, "manual_done": all(done is not False for _label, done in manual)}


# ---------- S1: onboarding readiness ----------
# Each stage needs everything before it, read from a live answer of the copy (never from what was stored before):
#   registered  - on this panel, with its control key
#   provisioned - the operator says, by hand, that the server is installed (never guessed)
#   verified    - the copy answers now, as the installation the operator confirmed
#   ready       - and it holds the current package and trial, billing is active, its owner has logged in after
#                 provisioning, every check is green and a backup succeeded after provisioning, in the last 26 hours
#                 (times judged by the copy's own clock: nothing after its "now")
# Anything missing, unreadable or old counts as not done (fail closed).

FRESH_ANSWER = timedelta(minutes=10)
FRESH_BACKUP = timedelta(hours=26)
REQUIRED_CHECKS = {"Backups", "Restore test"}  # every copy reports both (system_check.check_connections)
ACTIVE_BILLING = {"pilot", "trial", "paid", "due", "open"}  # not grace or paused (subscription.state); "open" = no date set
STAGES = {"registered": _("Registered"), "provisioned": _("Provisioned"), "verified": _("Verified"),
          "ready": _("Ready")}


def _when(value):
    from datetime import datetime

    if not isinstance(value, str):
        return None
    try:
        moment = datetime.fromisoformat(value)
    except ValueError:
        return None
    return moment if timezone.is_aware(moment) else None


def readiness(clinic, st, now=None):
    """{"stage", "label", "checks": [(label, ok)], "answer_ok", "identity"} for one clinic and its live status st."""
    now = now or timezone.now()
    st = st if isinstance(st, dict) else {"error": "no answer"}
    answered = _when(st.get("now"))
    answer_ok = not st.get("error") and answered is not None and abs(now - answered) <= FRESH_ANSWER
    reported = st.get("installation_id") if answer_ok and isinstance(st.get("installation_id"), str) else ""
    identity_ok = bool(clinic.installation_id) and reported == clinic.installation_id
    provisioned = clinic.provisioned_at

    def after_provisioning(value):  # a real moment between provisioning and the copy's own "now", never in the future
        moment = _when(value)
        return moment is not None and answer_ok and provisioned is not None and provisioned <= moment <= answered

    backup = _when(st.get("last_backup"))
    worker = _when(st.get("worker_seen"))
    checks_list = st.get("checks") if isinstance(st.get("checks"), list) else []
    trial_seen = st.get("trial_until")
    trial_seen = trial_seen.isoformat() if hasattr(trial_seen, "isoformat") else trial_seen
    # the field must be there: an explicit null means "no trial", a missing one is not an answer
    trial_ok = ("trial_until" in st and not clinic.trial_pending
                and trial_seen == (clinic.trial_until.isoformat() if clinic.trial_until else None))
    review = st.get("pilot_review_on")
    pilot_ok = (not clinic.pilot_pending and st.get("free_pilot", False) is clinic.free_pilot
                and (review.isoformat() if hasattr(review, "isoformat") else review)
                == (clinic.pilot_review_on.isoformat() if clinic.pilot_review_on else None))
    owner_ok = after_provisioning(st.get("owner_login"))
    checks_ok = (REQUIRED_CHECKS <= {c.get("name") for c in checks_list if isinstance(c, dict) and isinstance(c.get("name"), str)}
                 and all(isinstance(c, dict) and c.get("ok") is True for c in checks_list))
    backup_ok = after_provisioning(st.get("last_backup")) and answered - backup <= FRESH_BACKUP
    ready_checks = [
        (_("Free or paying: the copy says the same as the panel"), pilot_ok and trial_ok),
        (_("The current package (v%(v)s) is confirmed by the copy") % {"v": clinic.config_version},
         bool(clinic.plan) and not clinic.package_pending and st.get("applied") is True),
        (_("The clinic owner has logged in"), owner_ok),
        (_("Billing is active (trial or paid)"),
         isinstance(st.get("billing_state"), str) and st["billing_state"] in ACTIVE_BILLING),
        (_("Background worker"), answer_ok and worker is not None
         and timedelta(0) <= answered - worker <= timedelta(minutes=5)),
        (_("Every connection is working, backups and the restore test included"), checks_ok),
        (_("A backup succeeded after provisioning, in the last 26 hours"), backup_ok),
    ]
    checks = [(_("Installed and marked as provisioned by hand"), clinic.provisioned_at is not None),
              (_("The copy answers now"), answer_ok),
              (_("It answers as the confirmed installation"), identity_ok)] + ready_checks
    if clinic.provisioned_at is None:
        stage = "registered"
    elif not (answer_ok and identity_ok):
        stage = "provisioned"
    elif not all(ok for _label, ok in ready_checks):
        stage = "verified"
    else:
        stage = "ready"
    mismatch = bool(clinic.installation_id and reported and reported != clinic.installation_id)
    return {"stage": stage, "label": STAGES[stage], "checks": checks, "answer_ok": answer_ok, "reported": reported,
            "mismatch": mismatch, "pilot_ok": pilot_ok, "free_ok": pilot_ok and trial_ok, "owner_ok": owner_ok,
            "checks_ok": checks_ok, "backup_ok": backup_ok}
