"""Preventivi (quotations), spec §10. Design: docs/PREVENTIV.md.

A Quotation is the stable thing with a reference (DDC1026-MF). Each change after it has been sent is a
new QuotationVersion; old versions keep their lines, prices, texts and status forever.
"""

from datetime import timedelta

from django.core.validators import MinValueValidator
from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.core.models import ArchivableModel, SampleDataMixin
from apps.core.money import Currency
from apps.core.storage import private_storage


class Quotation(ArchivableModel, SampleDataMixin):
    KEPT_HOURS = 6  # a deleted preventiv can be restored for this long, then it is removed for good (tasks.purge_deleted)

    person = models.ForeignKey("people.Person", on_delete=models.PROTECT, related_name="quotations")
    reference = models.CharField(_("reference"), max_length=30, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        verbose_name = _("preventiv")
        verbose_name_plural = _("preventivi")

    def __str__(self):
        return self.reference

    @property
    def current(self):
        return self.versions.order_by("-version_no").first()

    @property
    def removed_at(self):
        """When a deleted preventiv goes for good."""
        return self.archived_at + timedelta(hours=self.KEPT_HOURS) if self.archived_at else None


class QuotationVersion(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", _("Draft")
        SENT = "sent", _("Sent")
        ACCEPTED = "accepted", _("Accepted")
        DECLINED = "declined", _("Declined")
        EXPIRED = "expired", _("Expired")
        REPLACED = "replaced", _("Replaced by a newer version")

    class Discount(models.TextChoices):
        NONE = "none", _("No discount")
        PERCENT = "percent", _("Percentage")
        AMOUNT = "amount", _("Fixed amount")

    class PaymentPlan(models.TextChoices):
        NONE = "none", _("Not shown")
        BY_VISIT = "by_visit", _("Per visit")
        SPLIT = "split", _("50 / 50")
        CUSTOM = "custom", _("Custom amounts")

    class Language(models.TextChoices):
        ITALIAN = "it", "Italiano"
        ENGLISH = "en", "English"
        ALBANIAN = "sq", "Shqip"  # local patients (owner, 2026-12-11)

    # CASCADE: a deleted preventiv is removed with all its versions after 6 hours (and sample data when purged).
    quotation = models.ForeignKey(Quotation, on_delete=models.CASCADE, related_name="versions")
    version_no = models.PositiveSmallIntegerField(default=1)
    status = models.CharField(_("status"), max_length=10, choices=Status.choices, default=Status.DRAFT, db_index=True)
    language = models.CharField(_("language"), max_length=2, choices=Language.choices, default=Language.ITALIAN)
    currency = models.CharField(_("currency"), max_length=3, choices=Currency.choices, default=Currency.EUR)
    rate_used = models.DecimalField(
        _("lek per euro used"), max_digits=12, decimal_places=4, null=True, blank=True,
        help_text=_("Frozen when list prices were converted to lek."),
    )
    title = models.CharField(_("title"), max_length=120, blank=True)
    subtitle = models.CharField(_("subtitle"), max_length=200, blank=True)
    summary = models.TextField(_("summary box"), blank=True)
    valid_days = models.PositiveSmallIntegerField(_("valid for (days)"), default=7)
    discount_type = models.CharField(_("discount"), max_length=8, choices=Discount.choices, default=Discount.NONE)
    discount_value = models.DecimalField(_("discount value"), max_digits=10, decimal_places=2, default=0, validators=[MinValueValidator(0)])
    previous_quote_amount = models.DecimalField(
        _("earlier quote amount"), max_digits=10, decimal_places=2, null=True, blank=True, validators=[MinValueValidator(0)],
        help_text=_("Optional. Shows the saving compared with a quote given before."),
    )
    show_standard_prices = models.BooleanField(_("show standard prices and savings"), default=True)
    payment_plan = models.CharField(_("payment plan"), max_length=10, choices=PaymentPlan.choices, default=PaymentPlan.SPLIT)
    installments = models.JSONField(default=list, blank=True, help_text="Custom plan: [{label, amount}]")
    notes = models.TextField(_("notes on the preventiv"), blank=True)
    internal_note = models.TextField(_("internal note"), blank=True, help_text=_("Never printed."))

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    sent_at = models.DateTimeField(_("sent"), null=True, blank=True)
    valid_until = models.DateField(_("valid until"), null=True, blank=True)
    locked_at = models.DateTimeField(null=True, blank=True)
    totals = models.JSONField(default=dict, blank=True, help_text="Frozen totals per option when locked.")
    accepted_on = models.DateField(_("accepted on"), null=True, blank=True)
    accepted_option = models.ForeignKey("QuotationOption", null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    decision_note = models.CharField(_("note on the decision"), max_length=250, blank=True)
    pdf = models.FileField(_("PDF"), storage=private_storage, upload_to="quotations/", blank=True,
                           help_text=_("Created once when the version is sent; never changed afterwards."))

    class Meta:
        ordering = ["quotation", "-version_no"]
        constraints = [models.UniqueConstraint(fields=["quotation", "version_no"], name="one_version_number_per_quotation")]

    def __str__(self):
        return f"{self.quotation.reference} v{self.version_no}"

    @property
    def is_locked(self):
        return self.locked_at is not None

    @property
    def display_ref(self):
        return self.quotation.reference if self.version_no == 1 else f"{self.quotation.reference} v{self.version_no}"


class QuotationOption(models.Model):
    """Alternative groups, e.g. "Option A – metal-ceramic" and "Option B – zirconia"."""

    version = models.ForeignKey(QuotationVersion, on_delete=models.CASCADE, related_name="options")
    label = models.CharField(_("option name"), max_length=120)
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["order", "id"]

    def __str__(self):
        return self.label


class QuotationLine(models.Model):
    """One treatment line. Name, description and prices are copies, so the price list can change freely."""

    version = models.ForeignKey(QuotationVersion, on_delete=models.CASCADE, related_name="lines")
    option = models.ForeignKey(QuotationOption, null=True, blank=True, on_delete=models.CASCADE, related_name="lines",
                               verbose_name=_("option"), help_text=_("Empty = part of every option."))
    service = models.ForeignKey("catalogue.Service", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    name = models.CharField(_("treatment"), max_length=200)
    description = models.CharField(_("description"), max_length=300, blank=True)
    teeth = models.JSONField(_("teeth"), default=list, blank=True)
    visit_no = models.PositiveSmallIntegerField(_("visit"), null=True, blank=True)
    quantity = models.PositiveSmallIntegerField(_("quantity"), default=1, validators=[MinValueValidator(1)])
    unit_price = models.DecimalField(_("price"), max_digits=10, decimal_places=2, default=0, validators=[MinValueValidator(0)])
    standard_price = models.DecimalField(_("standard price"), max_digits=10, decimal_places=2, null=True, blank=True, validators=[MinValueValidator(0)])
    is_included = models.BooleanField(_("included (free)"), default=False)
    price_changed = models.BooleanField(default=False, help_text="Price differs from the price list.")
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["order", "id"]

    def __str__(self):
        return f"{self.quantity} × {self.name}"

    @property
    def amount(self):
        from .totals import line_amount

        return line_amount(self, self.version.currency)


class QuotationExtra(models.Model):
    """An extra cost typed freely, e.g. "Travel costs" or "Hotel, 3 nights". Added to the total, never discounted."""

    version = models.ForeignKey(QuotationVersion, on_delete=models.CASCADE, related_name="extras")
    name = models.CharField(_("extra cost"), max_length=200)
    amount = models.DecimalField(_("amount"), max_digits=10, decimal_places=2, default=0, validators=[MinValueValidator(0)])
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["order", "id"]

    def __str__(self):
        return self.name


class QuotationText(models.Model):
    """A text section printed on the preventiv, copied from the library and editable per preventiv."""

    version = models.ForeignKey(QuotationVersion, on_delete=models.CASCADE, related_name="texts")
    source = models.ForeignKey("catalogue.TextBlock", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    visit_no = models.PositiveSmallIntegerField(
        _("visit"), null=True, blank=True,
        help_text=_("A visit section: the PDF adds the amount of the treatments planned for that visit."),
    )
    title = models.CharField(_("title"), max_length=120)
    body = models.TextField(_("text"), blank=True)
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["visit_no", "order", "id"]

    def __str__(self):
        return self.title

