"""Visits (step A9b): the patient's trips to the clinic, planned or done, with the treatments and this patient's prices.

"Visit 1" and "Visit 2" match the visits on the preventiv. Since 2026-10-26 a visit is linked to a preventiv and is
worth half of its promotional price (Visit 1 the first half, Visit 2 the second); visits made before keep their
treatment rows and prices.
Travel (flights, hotels) attaches to a visit in step D3.
"""

from django.core.validators import MinValueValidator
from django.db import models
from django.utils.functional import cached_property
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
    internal_note = models.TextField(_("clinical note"), blank=True,  # dental record: shown on the Visits tab, never printed
                                     help_text=_("What the doctor found and did. Never printed."))
    quotation_version = models.ForeignKey("quotations.QuotationVersion", null=True, blank=True, on_delete=models.SET_NULL,
                                          related_name="visits", verbose_name=_("from preventiv"))
    doctor = models.ForeignKey("clinic.Doctor", null=True, blank=True, on_delete=models.PROTECT, related_name="visits",
                               verbose_name=_("doctor"))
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

    @cached_property
    def preventiv_total(self):
        """The linked preventiv's promotional price (the option the patient chose), or None."""
        version = self.quotation_version
        if version is None:
            return None
        options = calc.compute(version)["options"]
        chosen = next((r for r in options if r["option"] and r["option"].pk == version.accepted_option_id), options[0] if options else None)
        return chosen["total"] if chosen else None

    @property
    def share(self):
        """This visit's half of the preventiv: Visit 1 the first half, Visit 2 the rest (to the cent). None otherwise."""
        total = self.preventiv_total
        if total is None or self.number not in (1, 2):
            return None
        first = calc.rnd(total / 2, self.quotation_version.currency)
        return first if self.number == 1 else total - first

    @property
    def has_items(self):
        return bool(self.pk) and bool(self.items.all())

    @property
    def amount(self):
        """What this visit is worth: its own treatment rows (visits made before 2026-10-26), else its preventiv share."""
        if self.has_items:
            return self.total
        return self.share if self.share is not None else calc.ZERO

    @property
    def amount_currency(self):
        return self.quotation_version.currency if (self.quotation_version_id and not self.has_items) else self.currency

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
    # Who did this treatment when it is not the visit's doctor (owner, 2026-12-11: two doctors on one visit, each paid
    # for their own work). Empty = the visit's doctor.
    doctor = models.ForeignKey("clinic.Doctor", null=True, blank=True, on_delete=models.PROTECT, related_name="+",
                               verbose_name=_("doctor"))
    # Taxi, food, hotel… charged with the visit (owner, 2026-12-12): in the total, never a doctor's work.
    is_extra = models.BooleanField(_("other cost"), default=False)
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["order", "id"]

    def __str__(self):
        return f"{self.quantity} × {self.name}"

    @property
    def amount(self):
        return calc.line_amount(self, self.visit.currency)

    @property
    def done_by(self):
        return self.doctor or self.visit.doctor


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
