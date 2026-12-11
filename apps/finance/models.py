"""Money linked to a patient: payments (C1) and costs (C2). Financing (C3) will live here too.

Costs are kept in clearly separate groups (spec §18: "ad cost ≠ patient travel expense"):
getting the patient (the lead / ad cost), travel and stay, and clinic costs such as X-rays.
Every payment and cost keeps its euro value frozen with the exchange rate of its day (spec §13), so reports
never change when the rate changes. The price a patient pays comes from their visits (or the accepted preventiv):
there is no separate "charges" table.
"""

from decimal import Decimal

from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from django.utils.translation import pgettext_lazy

from apps.core.models import ArchivableModel, ExchangeRate, SampleDataMixin
from apps.core.money import Currency
from apps.core.storage import private_storage


def to_eur(amount, currency, rate=None):
    """(euro value, rate used). Lek is converted with the given rate or today's rate; euros stay as they are."""
    if amount is None:
        return None, None
    if currency == "EUR":
        return Decimal(amount).quantize(Decimal("0.01")), None
    if rate is None:
        current = ExchangeRate.current()
        if current is None:
            raise ValidationError(_("Add the EUR → ALL exchange rate in Settings first."))
        rate = current.all_per_eur
    return (Decimal(amount) / rate).quantize(Decimal("0.01")), rate


class FrozenEuroMixin(models.Model):
    """amount + currency, and the euro value frozen when the amount or currency is entered or changed."""

    rate_used = models.DecimalField(_("lek per euro used"), max_digits=12, decimal_places=4, null=True, blank=True)
    amount_eur = models.DecimalField(_("value in EUR"), max_digits=12, decimal_places=2, null=True, blank=True)

    class Meta:
        abstract = True

    def freeze_eur(self):
        old = type(self).all_objects.filter(pk=self.pk).values("amount", "currency").first() if self.pk else None
        if old is None or old["amount"] != self.amount or old["currency"] != self.currency or self.amount_eur is None:
            self.amount_eur, self.rate_used = to_eur(self.amount, self.currency)

    def save(self, *args, **kwargs):
        try:
            self.freeze_eur()
        except ValidationError:  # no rate yet: counted once a rate exists (forms ask for it first)
            self.amount_eur, self.rate_used = None, None
        super().save(*args, **kwargs)


class Payment(ArchivableModel, SampleDataMixin, FrozenEuroMixin):
    """Money received from (or returned to) a patient."""

    class Kind(models.TextChoices):
        DEPOSIT = "deposit", _("Deposit")
        PAYMENT = "payment", _("Payment")
        REFUND = "refund", _("Refund")

    class Status(models.TextChoices):
        PAID = "paid", pgettext_lazy("payment status", "Paid")
        EXPECTED = "expected", _("To be paid at the next visit")

    class Method(models.TextChoices):
        CASH = "cash", _("Cash")
        CARD = "card", _("Card")
        TRANSFER = "transfer", _("Bank transfer")
        FINANCING = "financing", _("Financing partner")
        OTHER = "other", _("Other")

    person = models.ForeignKey("people.Person", on_delete=models.PROTECT, related_name="payments")
    kind = models.CharField(_("type"), max_length=10, choices=Kind.choices, default=Kind.PAYMENT)
    status = models.CharField(_("status"), max_length=10, choices=Status.choices, default=Status.PAID, db_index=True,
                              help_text=_("“To be paid at the next visit” is not counted as paid until you mark it paid."))
    amount = models.DecimalField(_("amount"), max_digits=10, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))])
    currency = models.CharField(_("currency"), max_length=3, choices=Currency.choices, default=Currency.EUR)
    date = models.DateField(_("date"), default=timezone.localdate)
    method = models.CharField(_("how they paid"), max_length=10, choices=Method.choices, default=Method.CASH)
    visit = models.ForeignKey("visits.Visit", null=True, blank=True, on_delete=models.SET_NULL, related_name="payments",
                              verbose_name=_("visit"))
    note = models.CharField(_("note"), max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-date", "-id"]
        verbose_name = _("payment")
        verbose_name_plural = _("payments")

    def __str__(self):
        return f"{self.get_kind_display()} {self.amount} {self.currency}"

    @property
    def signed_eur(self):
        """Euro value counted in the balance: refunds count negative; a payment still to be made counts nothing."""
        if self.status == self.Status.EXPECTED:
            return Decimal("0")
        value = self.amount_eur or Decimal("0")
        return -value if self.kind == self.Kind.REFUND else value

    @property
    def number(self):
        return f"R{self.date:%Y}-{self.pk:05d}"


class Expense(ArchivableModel, SampleDataMixin, FrozenEuroMixin):
    class Category(models.TextChoices):
        LEAD = "lead", _("Lead / advertising cost")
        FLIGHT = "flight", _("Flight")
        HOTEL = "hotel", _("Hotel")
        TRANSFER = "transfer", _("Transfer / taxi")
        XRAY = "xray", _("X-ray / scan")
        OTHER = "other", _("Other")

    class Group(models.TextChoices):
        ACQUISITION = "acquisition", _("Getting the patient")
        TRAVEL = "travel", _("Travel and stay")
        CLINIC = "clinic", _("Clinic and other")

    class Status(models.TextChoices):
        PLANNED = "planned", pgettext_lazy("expense status", "Planned")
        PAID = "paid", pgettext_lazy("expense status", "Paid")
        CANCELLED = "cancelled", pgettext_lazy("expense status", "Cancelled")

    class PaidBy(models.TextChoices):
        CLINIC = "clinic", _("Clinic")
        PATIENT = "patient", _("Patient")

    GROUP_OF = {"lead": "acquisition", "flight": "travel", "hotel": "travel", "transfer": "travel",
                "xray": "clinic", "other": "clinic"}

    person = models.ForeignKey("people.Person", on_delete=models.PROTECT, related_name="expenses")
    category = models.CharField(_("category"), max_length=10, choices=Category.choices)
    description = models.CharField(_("description"), max_length=200, blank=True,
                                   help_text=_("e.g. Ryanair BGY–TIA 12.11, Hotel Rogner 3 nights"))
    amount = models.DecimalField(_("amount"), max_digits=10, decimal_places=2, validators=[MinValueValidator(0)])
    currency = models.CharField(_("currency"), max_length=3, choices=Currency.choices, default=Currency.EUR)
    date = models.DateField(_("date"), default=timezone.localdate)
    paid_by = models.CharField(_("paid by"), max_length=10, choices=PaidBy.choices, default=PaidBy.CLINIC)
    supplier = models.CharField(_("supplier"), max_length=120, blank=True)
    status = models.CharField(_("status"), max_length=10, choices=Status.choices, default=Status.PAID, db_index=True)
    visit = models.ForeignKey("visits.Visit", null=True, blank=True, on_delete=models.SET_NULL, related_name="expenses",
                              verbose_name=_("visit"))
    receipt = models.FileField(_("receipt"), storage=private_storage, upload_to="expenses/", blank=True,
                               help_text=_("Photo or PDF, up to 15 MB."))
    notes = models.TextField(_("notes"), blank=True)
    # Booking details (D3): flights, hotels and transfers are these same rows, never a second table.
    direction = models.CharField(_("trip"), max_length=10, blank=True, choices=[
        ("arrival", _("Arrival at the clinic")), ("departure", _("Going home"))])
    starts_at = models.DateTimeField(_("departs / check-in / pickup"), null=True, blank=True)
    ends_at = models.DateTimeField(_("lands / check-out"), null=True, blank=True)
    route = models.CharField(_("route or place"), max_length=120, blank=True, help_text=_("e.g. BGY → TIA, Hotel Rogner"))
    reference = models.CharField(_("booking reference"), max_length=60, blank=True, help_text=_("e.g. flight FR1234 or booking code"))
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-date", "-id"]
        verbose_name = _("expense")
        verbose_name_plural = _("expenses")

    def __str__(self):
        return f"{self.get_category_display()} {self.amount} {self.currency}"

    @property
    def group(self):
        return self.GROUP_OF[self.category]

    def get_group_display(self):
        return self.Group(self.group).label


class ClinicCost(ArchivableModel, FrozenEuroMixin):
    """A cost of the clinic itself, not of one patient: water, electricity, rent, implants and materials (owner,
    2026-12-11). It belongs to Klinika, to Meta or to both; a shared cost is split by ClinicSettings.klinika_share."""

    class Part(models.TextChoices):
        KLINIKA = "klinika", _("Klinika")
        META = "meta", _("Meta")
        SHARED = "shared", _("Both (shared)")

    date = models.DateField(_("date"), default=timezone.localdate)
    kind = models.CharField(_("type"), max_length=60, help_text=_("e.g. Water, Electricity, Implants. Type a new one if it is missing."))
    description = models.CharField(_("description"), max_length=200, blank=True)
    amount = models.DecimalField(_("amount"), max_digits=10, decimal_places=2, validators=[MinValueValidator(0)])
    currency = models.CharField(_("currency"), max_length=3, choices=Currency.choices, default=Currency.ALL)
    part = models.CharField(_("belongs to"), max_length=10, choices=Part.choices, default=Part.KLINIKA)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-date", "-id"]
        verbose_name = _("clinic cost")
        verbose_name_plural = _("clinic costs")

    def __str__(self):
        return f"{self.kind} {self.amount} {self.currency}"

    def share_eur(self, part, klinika_share):
        """The euro value counted in a Finances tab ("all", "klinika" or "meta")."""
        value = self.amount_eur or Decimal("0")
        if part == "all" or self.part == part:
            return value
        if self.part != self.Part.SHARED:
            return Decimal("0")
        percent = klinika_share if part == "klinika" else 100 - klinika_share
        return (value * percent / 100).quantize(Decimal("0.01"))


class DoctorPayout(ArchivableModel):
    """Money handed to a doctor: by the clinic (their share) or by another doctor (what one doctor owed another).
    Kept in its own currency: doctors' balances are never converted (Finances → Doctors)."""

    date = models.DateField(_("date"), default=timezone.localdate)
    to_doctor = models.ForeignKey("clinic.Doctor", on_delete=models.PROTECT, related_name="payouts_received",
                                  verbose_name=_("paid to"))
    from_doctor = models.ForeignKey("clinic.Doctor", null=True, blank=True, on_delete=models.PROTECT,
                                    related_name="payouts_made", verbose_name=_("paid by"),
                                    help_text=_("Empty: the clinic paid. A doctor: one doctor paid another."))
    amount = models.DecimalField(_("amount"), max_digits=10, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))])
    currency = models.CharField(_("currency"), max_length=3, choices=Currency.choices, default=Currency.ALL)
    note = models.CharField(_("note"), max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-date", "-pk"]
        verbose_name = _("payment to a doctor")
        verbose_name_plural = _("payments to doctors")

    def clean(self):
        if self.from_doctor_id and self.from_doctor_id == self.to_doctor_id:
            raise ValidationError(_("A doctor cannot pay themselves."))

    def __str__(self):
        return f"{self.date:%d.%m.%Y} {self.to_doctor} {self.amount} {self.currency}"
