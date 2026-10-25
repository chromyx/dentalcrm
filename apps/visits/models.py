"""Visits (step A9b): the patient's trips to the clinic, planned or done, with the treatments and this patient's prices.

"Visit 1" and "Visit 2" match the visits on the preventiv. A visit can be filled in from an accepted preventiv.
Travel (flights, hotels) attaches to a visit in step D3.
"""

from django.core.validators import MinValueValidator
from django.db import models
from django.utils.formats import date_format
from django.utils.translation import gettext_lazy as _
from django.utils.translation import pgettext_lazy

from apps.core.models import ArchivableModel, SampleDataMixin
from apps.core.money import Currency
from apps.quotations import totals as calc


class Visit(ArchivableModel, SampleDataMixin):
    class Status(models.TextChoices):
        PROJECTED = "projected", pgettext_lazy("visit status", "Projected")
        BOOKED = "booked", pgettext_lazy("visit status", "Booked")
        DONE = "done", pgettext_lazy("visit status", "Done")

    person = models.ForeignKey("people.Person", on_delete=models.PROTECT, related_name="visits")
    number = models.PositiveSmallIntegerField(_("visit number"), default=1, validators=[MinValueValidator(1)])
    status = models.CharField(_("status"), max_length=10, choices=Status.choices, default=Status.PROJECTED, db_index=True)
    date = models.DateField(_("date"), null=True, blank=True,
                            help_text=_("Planned date, or the day it took place. Can stay empty while only projected."))
    end_date = models.DateField(_("until"), null=True, blank=True, help_text=_("Optional, for visits over several days."))
    currency = models.CharField(_("currency"), max_length=3, choices=Currency.choices, default=Currency.EUR)
    discount = models.DecimalField(_("discount"), max_digits=10, decimal_places=2, default=0, validators=[MinValueValidator(0)],
                                   help_text=_("Fixed amount taken off the visit total."))
    notes = models.TextField(_("notes on the visit PDF"), blank=True)
    internal_note = models.TextField(_("internal note"), blank=True, help_text=_("Never printed."))
    quotation_version = models.ForeignKey("quotations.QuotationVersion", null=True, blank=True, on_delete=models.SET_NULL,
                                          related_name="visits", verbose_name=_("from preventiv"))
    done_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["number", "date", "id"]
        verbose_name = _("visit")
        verbose_name_plural = _("visits")

    def __str__(self):
        return f"{self.person} – {self.label}"

    @property
    def label(self):
        return _("Visit %(n)s") % {"n": self.number}

    @property
    def tag(self):
        """The automatic tag on the profile, e.g. "Visit 1 projected 08.11"."""
        text = _("Visit %(n)s %(status)s") % {"n": self.number, "status": self.get_status_display().lower()}
        return f"{text} {date_format(self.date, 'd.m')}" if self.date else text

    @property
    def subtotal(self):
        return sum((item.amount for item in self.items.all()), calc.ZERO)

    @property
    def total(self):
        subtotal = self.subtotal
        return subtotal - min(calc.rnd(self.discount, self.currency), subtotal)


class VisitItem(models.Model):
    """A treatment planned or done at the visit. Name and price are copies, so the price list can change freely."""

    visit = models.ForeignKey(Visit, on_delete=models.CASCADE, related_name="items")
    service = models.ForeignKey("catalogue.Service", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    name = models.CharField(_("treatment"), max_length=200)
    teeth = models.JSONField(_("teeth"), default=list, blank=True)
    quantity = models.PositiveSmallIntegerField(_("quantity"), default=1, validators=[MinValueValidator(1)])
    unit_price = models.DecimalField(_("price"), max_digits=10, decimal_places=2, default=0, validators=[MinValueValidator(0)])
    is_included = models.BooleanField(_("included (free)"), default=False)
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["order", "id"]

    def __str__(self):
        return f"{self.quantity} × {self.name}"

    @property
    def amount(self):
        return calc.line_amount(self, self.visit.currency)


class Appointment(models.Model):
    """A time at the clinic during a visit, e.g. "Mon 10:00 implants", "Thu 15:00 check" (D1).
    Appointments live inside visits: one place, one calendar."""

    class Status(models.TextChoices):
        PLANNED = "planned", pgettext_lazy("appointment status", "Planned")
        DONE = "done", pgettext_lazy("appointment status", "Done")
        NO_SHOW = "no_show", _("No-show")
        CANCELLED = "cancelled", pgettext_lazy("appointment status", "Cancelled")

    visit = models.ForeignKey(Visit, on_delete=models.CASCADE, related_name="appointments")
    starts_at = models.DateTimeField(_("date and time"))
    duration_minutes = models.PositiveSmallIntegerField(_("duration (minutes)"), default=60, validators=[MinValueValidator(5)])
    what = models.CharField(_("what"), max_length=200, blank=True, help_text=_("e.g. Implants, Check, Crowns fitting"))
    status = models.CharField(_("status"), max_length=10, choices=Status.choices, default=Status.PLANNED, db_index=True)
    notes = models.CharField(_("note"), max_length=250, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["starts_at", "id"]
        verbose_name = _("appointment")
        verbose_name_plural = _("appointments")

    def __str__(self):
        return f"{self.starts_at:%d.%m %H:%M} {self.what}".strip()

    @property
    def ends_at(self):
        from datetime import timedelta

        return self.starts_at + timedelta(minutes=self.duration_minutes)
