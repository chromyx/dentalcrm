"""P2f: a new clinic from the platform panel (Kartela clinics → New clinic).

The panel does what it can by itself: registers the clinic, makes and stores its control key (encrypted), records
the requested package (plan, modules, price) and trial, and delivers both by itself once the copy answers
(plans.retry_pending). What only a person can do (server, buckets, DNS, first login) is listed as manual steps.
Pressing "Create" again with the same short name never makes a second clinic: it opens the same one's steps."""

import secrets
from datetime import timedelta
from decimal import Decimal

from django import forms
from django.core.exceptions import ValidationError
from django.core.validators import URLValidator
from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.text import slugify
from django.utils.translation import gettext_lazy as _

from .models import ManagedClinic
from .plans import MODULES, PRICES, effective

KARTELA_DOMAIN = "kartela.al"
LANGUAGES = [("sq", "Shqip"), ("it", "Italiano"), ("en", "English")]
CURRENCIES = [("ALL", "Lek (ALL)"), ("EUR", "Euro (EUR)"), ("USD", "Dollar (USD)")]


class NewClinicForm(forms.Form):
    name = forms.CharField(label=_("Clinic"), max_length=100)
    slug = forms.SlugField(label=_("Short name"), max_length=50, help_text=_("e.g. smile: smile.kartela.al, buckets smile-…"))
    domain = forms.CharField(label=_("Address"), max_length=200, required=False,
                             help_text=_("Empty = <short name>.kartela.al"))
    admin_username = forms.CharField(label=_("Clinic owner's login name"), max_length=150)
    admin_email = forms.EmailField(label=_("Clinic owner's e-mail"), required=False)
    contact = forms.CharField(label=_("Contact (phone or e-mail)"), max_length=200, required=False)
    language = forms.ChoiceField(label=_("Language"), choices=LANGUAGES)
    currency = forms.ChoiceField(label=_("Main currency"), choices=CURRENCIES)
    plan = forms.ChoiceField(label=_("Requested plan"), choices=[("klinika", "Klinika · €39"), ("pro", "Pro · €79")])
    price = forms.DecimalField(label=_("Manual monthly price in EUR"), decimal_places=2, max_digits=8,
                               min_value=Decimal("0"), required=False)
    trial_days = forms.IntegerField(label=_("Free trial (days)"), min_value=0, max_value=90, initial=0)
    control_key = forms.CharField(label=_("Control key"), required=False, widget=forms.PasswordInput,
                                  help_text=_("Empty = the panel makes one. Or paste KARTELA_CONTROL_KEY from new_clinic."))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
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
        domain = (data["domain"].strip().lower() or f"{data['slug']}.{KARTELA_DOMAIN}").removeprefix("https://").rstrip("/")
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

    trial = timezone.localdate() + timedelta(days=data["trial_days"]) if data["trial_days"] else None
    return ManagedClinic.objects.create(
        name=data["name"].strip(), url=data["url"], slug=data["slug"],
        token_encrypted=encrypt(data["control_key"] or secrets.token_urlsafe(32)),
        plan=data["plan"], module_overrides=data["overrides"], monthly_price_eur=data["price"],
        config_version=1, package_requested_at=timezone.now(), trial_until=trial, trial_pending=bool(trial),
        language=data["language"], currency=data["currency"], admin_username=data["admin_username"].strip(),
        admin_email=data["admin_email"], contact=data["contact"].strip())


def steps(clinic):
    """What the panel did by itself (done or still on its way) and what a person still has to do, in order."""
    domain = clinic.url.removeprefix("https://")
    slug = clinic.slug or slugify(clinic.name)
    language = dict(LANGUAGES).get(clinic.language, clinic.language or "—")
    automatic = [
        (_("Registered on this panel, with its own control key (stored encrypted)"), True),
        (_("Package v%(v)s (%(plan)s, €%(price)s) delivered and confirmed by the clinic's copy")
         % {"v": clinic.config_version, "plan": clinic.get_plan_display(), "price": clinic.requested_price},
         not clinic.package_pending),
    ]
    if clinic.trial_until:
        automatic.append((_("Free trial until %(d)s delivered to the copy") % {"d": clinic.trial_until.strftime("%d.%m.%Y")},
                          not clinic.trial_pending))
    manual = [
        _("On the computer: python manage.py new_clinic %(slug)s --domain %(domain)s --owner %(owner)s --plan %(plan)s")
        % {"slug": slug, "domain": domain, "owner": clinic.admin_username or "owner", "plan": clinic.plan},
        _("In clinics/%(slug)s.env replace KARTELA_CONTROL_KEY with the key below (the panel's key)") % {"slug": slug},
        _("Server, Cloudflare R2 and Backblaze B2 buckets, Coolify database and Redis: steps 1–4 of clinics/%(slug)s.md")
        % {"slug": slug},
        _("Coolify: paste the .env lines and deploy; DNS: %(domain)s → the server") % {"domain": domain},
        _("First login: the owner runs ensure_admin as %(owner)s (password typed by the owner)")
        % {"owner": clinic.admin_username or "owner"},
        _("Settings → Clinic details: main currency %(currency)s; the team picks %(language)s on the login page")
        % {"currency": clinic.currency or "—", "language": language},
        _("Settings → System check all green, Backups → Back up now = OK"),
    ]
    return {"automatic": automatic, "manual": manual}
