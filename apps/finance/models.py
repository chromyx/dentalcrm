"""Money linked to a patient. Step C2 (started early, 2026-10-25): every cost on the patient's file.

Costs are kept in clearly separate groups (spec §18: "ad cost ≠ patient travel expense"):
getting the patient (the lead / ad cost), travel and stay, and clinic costs such as X-rays.
Payments, balances and financing follow in C1 and C3 and will live in this app too.
"""

from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from django.utils.translation import pgettext_lazy

from apps.core.models import ArchivableModel, SampleDataMixin
from apps.core.money import Currency
from apps.core.storage import private_storage


class Expense(ArchivableModel, SampleDataMixin):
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
