"""Price list, packages and reusable preventiv texts (spec §10). All editable in the app.

Prices here are only starting points: every preventiv line can be changed for that patient, and a
preventiv keeps its own copy of names and prices, so editing the list never changes old preventivs.
"""

from decimal import ROUND_HALF_UP, Decimal

from django.core.validators import MinValueValidator
from django.db import models
from django.utils.translation import get_language
from django.utils.translation import gettext_lazy as _

from apps.core.models import ArchivableModel
from apps.core.money import Currency


class Bilingual:
    """name / description / title / body in the current language, falling back to the other one.
    Albanian (Klinika, 2026-12-10) uses `<field>_sq` where the model has it, else Italian, else English."""

    def tr(self, field, language=None):
        lang = (language or get_language() or "en")[:2]
        if lang == "sq" and getattr(self, f"{field}_sq", ""):
            return getattr(self, f"{field}_sq")
        first, second = (f"{field}_it", f"{field}_en") if lang in ("it", "sq") else (f"{field}_en", f"{field}_it")
        return getattr(self, first) or getattr(self, second)


class ServiceCategory(Bilingual, models.Model):
    name_en = models.CharField(_("name (English)"), max_length=80)
    name_it = models.CharField(_("name (Italian)"), max_length=80, blank=True)
    order = models.PositiveSmallIntegerField(_("order"), default=0)

    class Meta:
        ordering = ["order", "name_en"]
        verbose_name = _("service category")
        verbose_name_plural = _("service categories")

    def __str__(self):
        return self.tr("name")


class Service(Bilingual, ArchivableModel):
    class Unit(models.TextChoices):
        EACH = "each", _("each")
        ARCH = "arch", _("per arch")
        TREATMENT = "treatment", _("per treatment")
        GRAM = "gram", _("per gram")
        SESSION = "session", _("per session")

    class ListNote(models.TextChoices):
        NONE = "", _("none")
        NOT_INCLUDED = "not_included", _("Not included in the offer")
        UNLESS_MENTIONED = "unless_mentioned", _("Not included unless mentioned in the offer")

    category = models.ForeignKey(ServiceCategory, null=True, blank=True, on_delete=models.PROTECT, verbose_name=_("category"))
    name_en = models.CharField(_("name (English)"), max_length=150)
    name_it = models.CharField(_("name (Italian)"), max_length=150, blank=True)
    name_sq = models.CharField(_("name (Albanian)"), max_length=150, blank=True,
                               help_text=_("Shown in Klinika and on its receipts."))
    description_en = models.TextField(_("description (English)"), blank=True)
    description_it = models.TextField(_("description (Italian)"), blank=True)
    unit = models.CharField(_("unit"), max_length=10, choices=Unit.choices, default=Unit.EACH)
    price = models.DecimalField(_("price"), max_digits=10, decimal_places=2, default=Decimal("0"), validators=[MinValueValidator(0)])
    standard_price = models.DecimalField(
        _("standard price"), max_digits=10, decimal_places=2, null=True, blank=True, validators=[MinValueValidator(0)],
        help_text=_("Optional. Shown crossed out next to the price when a preventiv shows savings."),
    )
    currency = models.CharField(_("currency"), max_length=3, choices=Currency.choices, default=Currency.EUR)
    # Local (Albanian) patients pay their own prices in lek (owner, 2026-12-11); empty = the euro price at the day's rate.
    price_lek = models.DecimalField(_("price in Lek (local patients)"), max_digits=10, decimal_places=0, null=True, blank=True,
                                    validators=[MinValueValidator(0)],
                                    help_text=_("Used in Klinika. Empty: the euro price at the exchange rate in Settings."))
    included = models.BooleanField(
        _("included (free)"), default=False, help_text=_("Shown as INCLUDED instead of a price, e.g. 3D scan."),
    )
    price_list_note = models.CharField(
        _("note on the printed price list"), max_length=20, choices=ListNote.choices, blank=True, default="",
        help_text=_("Printed next to the price on the price list page at the end of every preventiv."))
    warranty_en = models.CharField(_("warranty (English)"), max_length=120, blank=True)
    warranty_it = models.CharField(_("warranty (Italian)"), max_length=120, blank=True)
    active = models.BooleanField(_("active"), default=True, help_text=_("Inactive services are hidden when building a preventiv."))
    notes = models.CharField(_("internal notes"), max_length=250, blank=True)
    order = models.PositiveSmallIntegerField(_("order"), default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["category__order", "order", "name_en"]
        verbose_name = _("service")
        verbose_name_plural = _("services")

    def lek_price(self, all_per_eur):
        """What a local patient pays in lek: the lek price, else the euro price at the rate rounded to 100, like the
        Klinika page (owner, 2026-12-10/11). None without a rate."""
        if self.price_lek is not None:
            return self.price_lek
        if self.currency == "ALL":
            return self.price
        return None if all_per_eur is None else (self.price * all_per_eur / 100).quantize(Decimal("1"), ROUND_HALF_UP) * 100

    def __str__(self):
        return self.tr("name")


class Package(ArchivableModel):
    """A saved group of services, e.g. "All-on-4", to fill a preventiv in one tap."""

    name = models.CharField(_("name"), max_length=120)
    description = models.CharField(_("description"), max_length=250, blank=True)
    active = models.BooleanField(_("active"), default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]
        verbose_name = _("package")
        verbose_name_plural = _("packages")

    def __str__(self):
        return self.name

    def total(self):
        return sum((line.amount for line in self.lines.select_related("service")), Decimal("0"))


class PackageLine(models.Model):
    package = models.ForeignKey(Package, on_delete=models.CASCADE, related_name="lines")
    service = models.ForeignKey(Service, on_delete=models.PROTECT, verbose_name=_("service"))
    quantity = models.PositiveSmallIntegerField(_("quantity"), default=1, validators=[MinValueValidator(1)])
    visit_no = models.PositiveSmallIntegerField(_("visit"), null=True, blank=True, help_text=_("1, 2… or empty."))
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["order", "id"]

    def __str__(self):
        return f"{self.quantity} × {self.service}"

    @property
    def amount(self):
        return Decimal("0") if self.service.included else self.service.price * self.quantity


class TextBlock(Bilingual, ArchivableModel):
    """Reusable preventiv sections ("Materials and quality", "Included services"...), written once."""

    class Kind(models.TextChoices):
        INCLUDED = "included", _("Included services")
        PAYMENT = "payment", _("Payment")
        CLINICAL = "clinical", _("Clinical phases")
        MATERIALS = "materials", _("Materials and quality")
        WARRANTY = "warranty", _("Warranty")
        DIAGNOSTICS = "diagnostics", _("Diagnostics")
        NOTE = "note", _("Clinical note")
        CONSENT = "consent", _("Consent form")  # printed from the patient's Documents → Consent forms, never on a preventiv
        OTHER = "other", _("Other")

    kind = models.CharField(_("kind"), max_length=15, choices=Kind.choices, default=Kind.OTHER)
    title_en = models.CharField(_("title (English)"), max_length=120)
    title_it = models.CharField(_("title (Italian)"), max_length=120, blank=True)
    body_en = models.TextField(_("text (English)"), blank=True)  # required by the form except on consent forms
    body_it = models.TextField(_("text (Italian)"), blank=True)
    title_sq = models.CharField(_("title (Albanian)"), max_length=120, blank=True)
    body_sq = models.TextField(_("text (Albanian)"), blank=True)
    default_on = models.BooleanField(_("ticked by default"), default=False, help_text=_("Pre-ticked on every new preventiv."))
    visit_no = models.PositiveSmallIntegerField(
        _("default text for visit"), null=True, blank=True,
        help_text=_("Used automatically as the description of visit 1, 2… when a preventiv has treatments for it."),
    )
    suggest_above = models.DecimalField(
        _("suggest when total is above (EUR)"), max_digits=10, decimal_places=2, null=True, blank=True,
        help_text=_("Optional. Only a suggestion: you still decide whether to include it."),
    )
    active = models.BooleanField(_("active"), default=True)
    order = models.PositiveSmallIntegerField(_("order"), default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["order", "title_en"]
        verbose_name = _("text block")
        verbose_name_plural = _("text blocks")

    def __str__(self):
        return self.tr("title")
