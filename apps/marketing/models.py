"""Leads and advertising from Meta (Facebook / Instagram), steps E2–E3. Setup guide: docs/META.md.

Leads are fetched from the chosen lead forms every 2 minutes; ad spend per campaign and day once a day.
A lead's cost is calculated from the spend (campaign spend in its month ÷ leads from that campaign that month),
so nothing is copied into expenses.
"""

from decimal import Decimal

from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.core import secrets
from apps.core.models import SampleDataMixin
from apps.core.money import Currency


class MetaConnection(models.Model):
    """The clinic's one connection to Meta. Only one row exists."""

    token_encrypted = models.TextField(blank=True)
    ad_account_id = models.CharField(_("ad account ID"), max_length=40, blank=True, help_text=_("Starts with act_"))
    page_id = models.CharField(max_length=40, blank=True)
    page_name = models.CharField(max_length=200, blank=True)
    active = models.BooleanField(_("import is on"), default=True)
    import_days = models.PositiveSmallIntegerField(_("import leads from the last … days"), default=90,
                                                   help_text=_("Older leads in Meta are left out."))
    old_before = models.DateTimeField(null=True, blank=True,
                                      help_text="Set by the first full import: leads received before it are marked Old.")
    last_full_import = models.DateTimeField(null=True, blank=True)
    connected_at = models.DateTimeField(null=True, blank=True)
    last_leads_sync = models.DateTimeField(null=True, blank=True)
    last_spend_sync = models.DateTimeField(null=True, blank=True)
    last_error = models.TextField(blank=True)
    last_error_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return self.page_name or "Meta"

    @classmethod
    def get(cls):
        obj, _created = cls.objects.get_or_create(pk=1)
        return obj

    @property
    def token(self):
        return secrets.decrypt(self.token_encrypted)

    def set_token(self, token):
        self.token_encrypted = secrets.encrypt(token.strip())

    @property
    def is_connected(self):
        return bool(self.token and self.page_id)


class MetaForm(models.Model):
    """A lead form on the clinic's page. Leads are imported only from forms that are switched on."""

    form_id = models.CharField(max_length=40, unique=True)
    name = models.CharField(_("form"), max_length=200)
    page_id = models.CharField(max_length=40, blank=True)  # the Facebook page it belongs to (Deni, IT...)
    page_name = models.CharField(max_length=200, blank=True)
    meta_leads = models.PositiveIntegerField(null=True, blank=True)  # Meta's own count of this form's leads
    meta_expired = models.PositiveIntegerField(null=True, blank=True)  # of those, older than 90 days: Meta no longer gives them
    status = models.CharField(max_length=20, blank=True)
    import_enabled = models.BooleanField(_("import leads"), default=True)
    is_older = models.BooleanField(_("Older leads"), default=False,
                                   help_text=_("Not one of the clinic's own forms (e.g. another business's webinars): its leads are Older, only the Owner sees them."))
    last_lead_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class AdSpend(SampleDataMixin, models.Model):
    """Spend of one campaign on one day: synced from Meta, or typed for other channels (then source = manual)."""

    class Source(models.TextChoices):
        META = "meta", "Meta"
        MANUAL = "manual", _("Entered by hand")

    source = models.CharField(max_length=10, choices=Source.choices, default=Source.META)
    date = models.DateField(_("date"), default=timezone.localdate, db_index=True)
    campaign_id = models.CharField(max_length=40, blank=True, db_index=True)
    campaign_name = models.CharField(_("campaign"), max_length=200)
    spend = models.DecimalField(_("spend"), max_digits=10, decimal_places=2, validators=[MinValueValidator(0)])
    currency = models.CharField(_("currency"), max_length=3, choices=Currency.choices, default=Currency.EUR)
    spend_eur = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    impressions = models.PositiveIntegerField(default=0)
    clicks = models.PositiveIntegerField(default=0)
    platform_leads = models.PositiveIntegerField(default=0, help_text="Leads as counted by Meta.")
    note = models.CharField(_("note"), max_length=200, blank=True)

    class Meta:
        ordering = ["-date", "campaign_name"]
        constraints = [models.UniqueConstraint(fields=["source", "campaign_id", "date"], condition=~models.Q(campaign_id=""),
                                               name="one_spend_row_per_campaign_and_day")]

    def __str__(self):
        return f"{self.date} {self.campaign_name} {self.spend}"

    def save(self, *args, **kwargs):
        from apps.finance.models import to_eur

        from django.core.exceptions import ValidationError

        try:
            self.spend_eur = to_eur(self.spend, self.currency)[0]
        except ValidationError:
            self.spend_eur = None
        super().save(*args, **kwargs)


class SyncRun(models.Model):
    """Every sync with Meta, for the connection page (what was imported, what failed)."""

    class Kind(models.TextChoices):
        LEADS = "leads", _("Leads")
        SPEND = "spend", _("Ad spend")
        FORMS = "forms", _("Forms")

    kind = models.CharField(max_length=10, choices=Kind.choices)
    started_at = models.DateTimeField(default=timezone.now)
    finished_at = models.DateTimeField(null=True, blank=True)
    ok = models.BooleanField(default=False)
    count = models.PositiveIntegerField(default=0)
    error = models.TextField(blank=True)

    class Meta:
        ordering = ["-started_at"]


ZERO = Decimal("0")


class CampaignGroup(models.Model):
    """A brand or line of ads, e.g. one per Facebook page or language ("IT"). A lead or a campaign belongs to the first
    group whose word appears (as a whole word, any capitals) in its campaign, ad set, ad or form name. The rest is
    "Other campaigns". Edited in Settings → Meta."""

    name = models.CharField(_("name"), max_length=80)
    words = models.CharField(_("words"), max_length=200, help_text=_("Comma-separated, e.g. Deni or IT"))
    order = models.PositiveSmallIntegerField(default=0)
    # For ads whose spend Meta can't give the CRM: every lead of the group costs this much, and what was spent
    # before `counted_from` is one starting amount (e.g. €4 a lead, plus what was spent until the CRM started).
    cost_per_lead = models.DecimalField(_("fixed cost per lead (€)"), max_digits=8, decimal_places=2, null=True, blank=True)
    spent_before = models.DecimalField(_("spent before (€)"), max_digits=10, decimal_places=2, null=True, blank=True)
    counted_from = models.DateField(_("counted from"), null=True, blank=True)

    class Meta:
        ordering = ["order", "name"]

    def __str__(self):
        return self.name

    @property
    def word_list(self):
        return [w.strip() for w in self.words.split(",") if w.strip()]
