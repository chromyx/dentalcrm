import math
from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from .money import Currency
from .storage import private_storage

hex_color = RegexValidator(r"^#[0-9A-Fa-f]{6}$", _("Use a colour like #967E80."))


class ActiveManager(models.Manager):
    def get_queryset(self):
        return super().get_queryset().filter(archived_at__isnull=True)


class ArchivableModel(models.Model):
    """Base for records that are archived instead of deleted (spec §20).

    `objects` hides archived rows; `all_objects` includes them. Archiving keeps related records and
    their history. Permanent deletion is only possible through `hard_delete()`, used by controlled admin tools.
    """

    archived_at = models.DateTimeField(_("archived"), null=True, blank=True, db_index=True)

    objects = ActiveManager()
    all_objects = models.Manager()

    class Meta:
        abstract = True
        base_manager_name = "all_objects"

    @property
    def is_archived(self):
        return self.archived_at is not None

    def archive(self):
        if self.archived_at is None:
            self.archived_at = timezone.now()
            self.save()

    def restore(self):
        if self.archived_at is not None:
            self.archived_at = None
            self.save()

    def delete(self, *args, **kwargs):
        raise ValidationError(_("Records are archived, not deleted. Use archive() instead."))

    def hard_delete(self):
        return super().delete()


class SampleDataMixin(models.Model):
    """Marks demo records so they are clearly labelled and can be removed before launch (spec §26)."""

    is_sample = models.BooleanField(_("sample data"), default=False, db_index=True)

    class Meta:
        abstract = True


class ClinicSettings(models.Model):
    """The clinic's branding and business defaults. There is exactly one row (spec §4, §23).

    Nothing in the app hard-codes the clinic name, logo or contacts: they all come from here.
    """

    name = models.CharField(_("clinic name"), max_length=120, default="DREAM DENTAL CLINIC")
    legal_name = models.CharField(_("legal / company name"), max_length=200, blank=True)
    tax_id = models.CharField(_("tax number (NIPT)"), max_length=40, blank=True)
    address = models.TextField(_("address"), blank=True)
    phone = models.CharField(_("phone"), max_length=40, blank=True)
    email = models.EmailField(_("email"), blank=True)
    website = models.URLField(_("website"), blank=True)
    google_maps_url = models.URLField(
        _("Google Maps link"), max_length=500, blank=True,
        help_text=_("The clinic on Google Maps: reviews and location. Printed as a link at the end of every preventiv."))
    logo = models.ImageField(_("logo"), storage=private_storage, upload_to="branding/", blank=True)
    app_icon = models.ImageField(_("app icon"), storage=private_storage, upload_to="branding/", blank=True,
                                 help_text=_("The picture in the browser tab and on the phone's home screen."))
    warranty_pdf = models.FileField(_("warranty PDF"), storage=private_storage, upload_to="documents/", blank=True,
                                    help_text=_("Added as the last pages of every preventiv PDF."))

    default_phone_region = models.CharField(
        _("default phone country"), max_length=2, default="IT",
        help_text=_("Used when a phone number is typed without +country code. Two letters, e.g. IT, AL."),
    )
    lead_stale_days = models.PositiveSmallIntegerField(
        _("lead turns red after (days without contact)"), default=1,
        help_text=_("On the lead board and the Today page."),
    )
    default_currency = models.CharField(
        _("default preventiv currency"), max_length=3, choices=Currency.choices, default=Currency.EUR
    )
    display_currency = models.CharField(
        _("approximate total shown in"), max_length=3, default="EUR",
        choices=[("EUR", "EUR (€)"), ("ALL", "ALL (lek)"), ("USD", "USD ($)")],
        help_text=_("Balances stay apart per currency; this only adds an approximate total, when every rate is known."))
    quote_validity_days = models.PositiveSmallIntegerField(_("preventiv validity (days)"), default=7)
    international_part = models.BooleanField(
        _("international patients (Leads, Campaigns, Meta)"), default=True,
        help_text=_("Switch off for a clinic that works only with local patients: Leads and Campaigns leave the menu."))
    quote_reference_prefix = models.CharField(
        _("preventiv reference prefix"), max_length=10, default="DDC",
        help_text=_("References look like DDC1026-MF: prefix, month and year, patient initials."),
    )
    followup_after_quote_days = models.PositiveSmallIntegerField(
        _("follow up a sent preventiv after (days)"), default=0,
        help_text=_("0 = off. Otherwise a follow-up is planned automatically when a preventiv is marked as sent."),
    )
    included_services_threshold = models.DecimalField(
        _("suggest 'included services' above (EUR)"), max_digits=10, decimal_places=2, default=Decimal("3000"),
        validators=[MinValueValidator(0)],
        help_text=_("Only a suggestion when building a preventiv. Nothing is added automatically."),
    )

    pdf_header_color = models.CharField(_("PDF header colour"), max_length=7, default="#967E80", validators=[hex_color])
    pdf_section_color = models.CharField(_("PDF section colour"), max_length=7, default="#F4E9EC", validators=[hex_color])
    pdf_total_color = models.CharField(_("PDF total colour"), max_length=7, default="#EDE1D8", validators=[hex_color])
    pdf_show_cents = models.BooleanField(_("show cents on PDFs"), default=False)
    # F2b: the doctor pay methods the Owner turned on (finance.DoctorAgreement.Method). Empty = off, nothing changes.
    doctor_pay_methods = models.JSONField(_("doctor pay methods"), default=list, blank=True)

    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = _("clinic settings")
        verbose_name_plural = _("clinic settings")

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        self.pk = 1  # singleton
        super().save(*args, **kwargs)

    @classmethod
    def get(cls):
        obj, created = cls.objects.get_or_create(pk=1)
        if created:  # a new install: start with the clinic's warranty, like migration 0010 does for an existing one
            obj.seed_warranty()
        return obj

    def seed_warranty(self):
        """DREAM's 10-year implant warranty PDF (apps/core/seed), when none is set. Never in another clinic's copy: it
        is in DREAM's name; they upload their own. A storage problem never stops anything: Settings takes it later."""
        if settings.OTHER_CLINIC:
            return
        import logging
        from pathlib import Path

        from django.core.files.base import ContentFile

        seed = Path(__file__).resolve().parent / "seed" / "garanzia_implanto_10_anni_it.pdf"
        if self.warranty_pdf or not seed.exists():
            return
        try:
            from apps.audit import recorder

            with recorder.system():  # automatic setup work is not a change in the History of changes
                self.warranty_pdf.save("warranty-garanzia-implanto-10-anni.pdf", ContentFile(seed.read_bytes()), save=False)
                self.save(update_fields=["warranty_pdf"])
        except Exception as exc:
            logging.getLogger(__name__).warning("Warranty PDF not stored, upload it in Settings: %s", exc)


class Tag(models.Model):
    """Editable labels for leads and patients (spec §7). Independent of WhatsApp labels."""

    name = models.CharField(_("name"), max_length=40, unique=True)
    color = models.CharField(_("colour"), max_length=7, default="#0F766E", validators=[hex_color])
    # set for the automatic tags (apps/people/auto_tags.py), which the CRM adds and removes by itself
    key = models.CharField(max_length=30, null=True, blank=True, unique=True, editable=False)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return str(self.label)

    @property
    def label(self):
        """The name to show: automatic tags in the CRM's language."""
        if self.key:
            from apps.people.auto_tags import AUTO

            return AUTO.get(self.key, self.name)
        return self.name

    @classmethod
    def get_or_create_by_name(cls, name):
        name = " ".join(name.split())[:40]
        existing = cls.objects.filter(name__iexact=name).first()
        return existing or cls.objects.create(name=name)


class ExchangeRate(models.Model):
    """EUR→ALL rate history. A new rate is always a new row; old rows are never edited (spec §13),
    so amounts converted in the past keep the rate they were converted with."""

    all_per_eur = models.DecimalField(
        _("lek per 1 euro"), max_digits=12, decimal_places=4, validators=[MinValueValidator(Decimal("0.0001"))]
    )
    effective_from = models.DateTimeField(_("valid from"), default=timezone.now)
    note = models.CharField(_("note"), max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-effective_from", "-id"]
        constraints = [models.CheckConstraint(condition=models.Q(all_per_eur__gt=0), name="exchange_rate_positive")]

    def __str__(self):
        return f"1 EUR = {self.all_per_eur} ALL"

    def save(self, *args, **kwargs):
        if self.pk is not None:
            raise ValidationError("Exchange rates are history and cannot be edited. Add a new rate instead.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Exchange rates are history and cannot be deleted.")

    @classmethod
    def current(cls, at=None):
        return cls.objects.filter(effective_from__lte=at or timezone.now()).first()


class Feedback(models.Model):
    """4.1 (pilot support): a note from anyone in the clinic to Kartela's support, written from any page.
    Kept here for the Owner (Settings → Notes to Kartela) and e-mailed once to the developer (settings.DEVELOPER)."""

    created_at = models.DateTimeField(_("written"), default=timezone.now)
    user = models.ForeignKey("accounts.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    page = models.CharField(_("page"), max_length=300, blank=True)
    text = models.TextField(_("note"), max_length=2000)
    sent_at = models.DateTimeField(null=True, blank=True)  # e-mailed to the developer (once)
    done_at = models.DateTimeField(_("handled"), null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return f"{self.created_at:%d.%m.%Y} {self.text[:40]}"


class Subscription(models.Model):
    """5.2: the paid-until date set from Kartela's control page, so no Redeploy is needed. Empty = PAID_UNTIL from the
    hosting variables (or never paused). One row (pk 1)."""

    paid_until = models.DateField(_("paid until"), null=True, blank=True)
    # P2f: a free trial until this day (set from the platform); it counts like a paid period, shown as "trial"
    trial_until = models.DateField(_("trial until"), null=True, blank=True)
    # Free until the operator starts charging this clinic (owner, 2026-12-16): no date pauses or warns meanwhile. The
    # review date is only a note of when to talk; nothing happens on it.
    free_pilot = models.BooleanField(_("free pilot"), default=False)
    pilot_review_on = models.DateField(_("pilot review"), null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = _("Kartela subscription")

    def __str__(self):
        return f"paid until {self.paid_until or '-'}"

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)


PLAN_CHOICES = [("klinika", "Klinika"), ("pro", "Pro")]


class ClinicPackage(models.Model):
    """P2b, on every clinic's copy: the package the operator sent, as received. One row (pk 1), kept apart from
    Subscription so the paid-until date and its history are never touched. Receipt only: nothing here switches a
    module on or off yet (module gating is the next step). No row or version 0 = KARTELA_PLAN from the settings."""

    plan = models.CharField(max_length=10, choices=PLAN_CHOICES, blank=True)
    config_version = models.PositiveIntegerField(default=0)
    module_overrides = models.JSONField(default=dict, blank=True)
    monthly_price_eur = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    received_at = models.DateTimeField(null=True, blank=True)
    # P2f: {module: {"off_at": iso, "on_at": iso}} when a module was switched off and on again, so work that arrives
    # for the gap (e.g. Meta leads) is flagged for review instead of being treated as new
    module_changes = models.JSONField(default=dict, blank=True)
    # The version the clinic's Owner/Admin last saw in the "your plan changed" window (owner, 2026-12-17)
    announced_version = models.PositiveIntegerField(default=0)

    class Meta:
        verbose_name = _("Kartela package")

    def __str__(self):
        return f"{self.plan or '-'} v{self.config_version}"

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)


class ClinicModules(models.Model):
    """The clinic Owner's own switches (Settings → Features), kept apart from ClinicPackage: the operator's package says
    what may be on, this says what the clinic wants off. One row (pk 1), made by the Owner's first save; no row = nothing
    is switched off, as before. A package that comes or goes never changes it."""

    off = models.JSONField(_("switched off"), default=list, blank=True)  # keys of plans.MODULES
    version = models.PositiveIntegerField(default=0)  # a page opened before another save is refused
    module_changes = models.JSONField(default=dict, blank=True)  # when each went off and on, like ClinicPackage's
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = verbose_name_plural = _("clinic features")

    def __str__(self):
        return str(_("Features"))

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)


class ManagedClinic(models.Model):
    """5.3: one clinic's copy on Kartela's control page (only on the copy with KARTELA_OPERATOR on). The control key
    is the KARTELA_CONTROL_KEY of that copy, stored encrypted (apps.core.secrets)."""

    name = models.CharField(_("clinic"), max_length=100)
    url = models.URLField(_("address"), help_text=_("e.g. https://smile.kartela.al"))
    token_encrypted = models.TextField(blank=True)
    plan = models.CharField(max_length=10, choices=[("klinika", "Klinika"), ("pro", "Pro")], blank=True)
    config_version = models.PositiveIntegerField(default=0)
    module_overrides = models.JSONField(default=dict, blank=True)
    monthly_price_eur = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    # P2b: the last version the clinic's copy confirmed it received, field by field. Lower than config_version = pending.
    acknowledged_version = models.PositiveIntegerField(default=0)
    acknowledged_at = models.DateTimeField(null=True, blank=True)
    # P2f: automatic delivery (plans.retry_pending): when the current version was requested, the last try and its error
    package_requested_at = models.DateTimeField(null=True, blank=True)
    last_sync_at = models.DateTimeField(null=True, blank=True)
    last_sync_error = models.CharField(max_length=300, blank=True)
    sync_attempts = models.PositiveIntegerField(default=0)
    # P2f: made from the panel (clinic_setup.create): short name, trial, and what the owner asked for at the start
    slug = models.SlugField(max_length=50, unique=True, null=True, blank=True)
    trial_until = models.DateField(null=True, blank=True)
    trial_pending = models.BooleanField(default=False)  # the trial date still has to reach the copy
    free_pilot = models.BooleanField(_("free pilot"), default=False)  # ended only by "start charging" (control.end_pilot)
    pilot_review_on = models.DateField(_("pilot review"), null=True, blank=True)  # a note: never charges or pauses
    pilot_pending = models.BooleanField(default=False)  # the pilot still has to reach the copy
    language = models.CharField(max_length=5, blank=True)
    currency = models.CharField(max_length=3, blank=True)
    admin_username = models.CharField(max_length=150, blank=True)
    admin_email = models.EmailField(blank=True)
    contact = models.CharField(max_length=200, blank=True)
    # S1: onboarding. Provisioned = the operator says the server is installed (by hand, explicitly); the installation id
    # the copy reported and the operator confirmed once (clinic_setup.readiness compares every live answer with it)
    provisioned_at = models.DateTimeField(null=True, blank=True)
    installation_id = models.CharField(max_length=36, blank=True)
    identity_confirmed_at = models.DateTimeField(null=True, blank=True)
    last_answer_at = models.DateTimeField(null=True, blank=True)  # the last fresh answer of that installation
    last_health = models.JSONField(default=dict, blank=True)  # A2: its health facts at last_answer_at (control.health)

    UNAPPLIED_AFTER_MINUTES = 60

    @property
    def package_pending(self):
        return bool(self.plan) and self.acknowledged_version != self.config_version

    @property
    def unapplied_warning(self):
        """A package still not applied an hour after it was requested: the panel shows it in red."""
        if not self.package_pending or self.package_requested_at is None:
            return False
        return timezone.now() - self.package_requested_at > timedelta(minutes=self.UNAPPLIED_AFTER_MINUTES)

    @property
    def requested_price(self):
        from .plans import PRICES

        return self.monthly_price_eur if self.monthly_price_eur is not None else PRICES.get(self.plan)

    created_at = models.DateTimeField(default=timezone.now)
    archived_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["name"]
        constraints = [models.UniqueConstraint(fields=["installation_id"], condition=~models.Q(installation_id=""),
                                               name="one_clinic_per_installation")]

    def __str__(self):
        return self.name


class SupportVisit(models.Model):
    """A1: one Kartela support entry into this copy (apps/core/support.py). Only the link's hash is kept; the visit
    lasts at most support.LENGTH and its start and end are in this clinic's History."""

    token_hash = models.CharField(max_length=64, unique=True)
    link_until = models.DateTimeField()  # the one-use link works until then
    started_at = models.DateTimeField(null=True, blank=True)
    ends_at = models.DateTimeField(null=True, blank=True)
    ended_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-link_until"]

    def __str__(self):
        return "Kartela support"

    @property
    def minutes(self):
        if not self.started_at:
            return None
        end = self.ended_at or min(timezone.now(), self.ends_at)
        return max(0, math.ceil((end - self.started_at).total_seconds() / 60))


class SupportSession(models.Model):
    """A1, on the operator's panel: a support visit to one clinic and its minutes, as that copy reports them."""

    clinic = models.ForeignKey(ManagedClinic, on_delete=models.PROTECT, related_name="support_sessions")
    visit = models.PositiveIntegerField()  # the SupportVisit's id on the clinic's copy
    started_at = models.DateTimeField(default=timezone.now)
    minutes = models.PositiveIntegerField(null=True, blank=True)  # None until the copy says the link was used

    class Meta:
        ordering = ["-started_at"]
        constraints = [models.UniqueConstraint(fields=["clinic", "visit"], name="one_session_per_support_visit")]

    def __str__(self):
        return f"Support {self.clinic}"
