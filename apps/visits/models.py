"""Visits (step A9b): the patient's trips to the clinic, planned or done, with the treatments and this patient's prices.

"Visit 1" and "Visit 2" match the visits on the preventiv. Since 2026-10-26 a visit is linked to a preventiv and is
worth half of its promotional price (Visit 1 the first half, Visit 2 the second); visits made before keep their
treatment rows and prices.
Travel (flights, hotels) attaches to a visit in step D3.
"""

from django.core.validators import MinValueValidator
from django.db import models, transaction
from django.utils.functional import cached_property
from django.utils.translation import gettext_lazy as _
from django.utils.translation import pgettext_lazy

from apps.core.models import ArchivableModel, SampleDataMixin
from apps.core.money import Currency
from apps.quotations import totals as calc


class Visit(ArchivableModel, SampleDataMixin):
    registration_key = models.CharField(max_length=36, null=True, unique=True, editable=False)
    registration_digest = models.CharField(max_length=64, blank=True, editable=False)

    class Pricing(models.TextChoices):  # the money side, apart from the clinical status (Klinika v2, 2026-12-12)
        AWAITING = "awaiting", _("Awaiting pricing")
        CONFIRMED = "confirmed", _("Total confirmed")
        FREE = "free", _("Free")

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
    # Work recorded today, priced later: a visit awaiting pricing never counts as money (owed, paid, free or earned).
    pricing = models.CharField(_("pricing"), max_length=10, choices=Pricing.choices, default=Pricing.CONFIRMED, db_index=True)
    agreed_total = models.DecimalField(_("agreed total"), max_digits=10, decimal_places=2, null=True, blank=True,
                                       validators=[MinValueValidator(0)],
                                       help_text=_("One price for all the treatments of the visit, instead of a price per treatment."))
    priced_at = models.DateTimeField(_("total confirmed"), null=True, blank=True)
    done_at = models.DateTimeField(null=True, blank=True)
    # K1a: the phase of an optional treatment plan this visit belongs to (one phase at most, so never counted twice)
    phase = models.ForeignKey("visits.PlanPhase", null=True, blank=True, on_delete=models.SET_NULL, related_name="visits",
                              verbose_name=_("plan phase"))
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["number", "date", "id"]
        verbose_name = _("visit")
        verbose_name_plural = _("visits")

    def __str__(self):
        return f"{self.person} – {self.label}"

    def save(self, *args, **kwargs):
        # K1a recheck: only the plan's own actions (update_fields with "phase") change the phase, so saving a visit
        # loaded before a link or a removal (mark_done, save_visit, Klinika) never undoes it nor brings it back
        if kwargs.get("update_fields") is None and not kwargs.get("force_insert") and not self._state.adding:
            kwargs["update_fields"] = [f.name for f in self._meta.concrete_fields if not f.primary_key and f.name != "phase"]
            self.phase_id = type(self)._base_manager.filter(pk=self.pk).values_list("phase_id", flat=True).first()
        super().save(*args, **kwargs)

    def _reminders(self):
        """Klinika's reminders about this visit (the check-up and "pays the rest by"), archived ones too."""
        from apps.people.models import FollowUp

        return FollowUp.all_objects.filter(rule_key__in=[f"klinika:{self.pk}", f"klinika-pay:{self.pk}"])

    @transaction.atomic
    def archive(self):
        """Removing a visit takes its reminders off the patient's file, Klinika and the calendar with it."""
        super().archive()
        for reminder in self._reminders():
            reminder.archive()

    @transaction.atomic
    def restore(self):
        super().restore()
        for reminder in self._reminders():
            reminder.restore()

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
        """Treatments (each priced, or the agreed total for all of them) plus the other costs (taxi, hotel…)."""
        if self.agreed_total is not None:
            extras = sum((item.amount for item in self.items.all() if item.is_extra), calc.ZERO)
            return calc.rnd(self.agreed_total, self.currency) + extras
        return sum((item.amount for item in self.items.all()), calc.ZERO)

    @property
    def total(self):
        if self.pricing == self.Pricing.FREE:
            return calc.ZERO
        subtotal = self.subtotal
        return subtotal - min(calc.rnd(self.discount, self.currency), subtotal)

    @property
    def is_priced(self):
        return self.pricing != self.Pricing.AWAITING

    @property
    def missing_prices(self):
        """Treatment rows still without a price (none count when the visit has an agreed total)."""
        if self.agreed_total is not None:
            return []
        return [i for i in self.items.all() if i.unit_price is None and not i.is_included]


class VisitItem(models.Model):
    """A treatment planned or done at the visit. Name and price are copies, so the price list can change freely."""

    visit = models.ForeignKey(Visit, on_delete=models.CASCADE, related_name="items")
    service = models.ForeignKey("catalogue.Service", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    name = models.CharField(_("treatment"), max_length=200)
    teeth = models.JSONField(_("teeth"), default=list, blank=True)
    quantity = models.PositiveSmallIntegerField(_("quantity"), default=1, validators=[MinValueValidator(1)])
    # None = no price yet (never the same as 0, which is a free treatment)
    unit_price = models.DecimalField(_("price"), max_digits=10, decimal_places=2, null=True, blank=True, default=None,
                                     validators=[MinValueValidator(0)])
    is_included = models.BooleanField(_("included (free)"), default=False)
    # Who did this treatment when it is not the visit's doctor (owner, 2026-12-11: two doctors on one visit, each paid
    # for their own work). Empty = the visit's doctor.
    doctor = models.ForeignKey("clinic.Doctor", null=True, blank=True, on_delete=models.PROTECT, related_name="+",
                               verbose_name=_("doctor"))
    # Taxi, food, hotel… charged with the visit (owner, 2026-12-12): in the total, never a doctor's work.
    is_extra = models.BooleanField(_("other cost"), default=False)
    # What the doctor did on this treatment (owner, 2026-12-17), typed on Klinika's visit page.
    note = models.TextField(_("note"), blank=True, default="")
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["order", "id"]

    def __str__(self):
        return f"{self.quantity} × {self.name}"

    def delete(self, *args, **kwargs):
        """L1 review: a line added to the bill from a recorded cost stays (deleting it would leave the cost charged
        nowhere, or charged twice when added again)."""
        from django.core.exceptions import ValidationError

        if self.pk and type(self).objects.filter(pk=self.pk, cost__isnull=False).exists():
            raise ValidationError(_("“%(name)s” was added from a recorded cost: it stays on the bill.") % {"name": self.name})
        return super().delete(*args, **kwargs)

    @property
    def amount(self):
        return calc.line_amount(self, self.visit.currency)

    @property
    def done_by(self):
        return self.doctor or self.visit.doctor


class VisitDoctorShare(models.Model):
    """How an agreed visit total is shared between the doctors who worked on it (only then: priced treatments share
    by their own prices). The parts add up to the agreed total; taxi, hotel… are never a doctor's."""

    visit = models.ForeignKey(Visit, on_delete=models.CASCADE, related_name="doctor_shares")
    doctor = models.ForeignKey("clinic.Doctor", on_delete=models.PROTECT, related_name="+", verbose_name=_("doctor"))
    amount = models.DecimalField(_("amount"), max_digits=10, decimal_places=2, validators=[MinValueValidator(0)])

    class Meta:
        constraints = [models.UniqueConstraint(fields=["visit", "doctor"], name="one_share_per_doctor")]

    def __str__(self):
        return f"{self.visit} {self.doctor} {self.amount}"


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
    # K1b: the chair (room); with the visit's doctor and the patient, no two planned appointments overlap on it
    chair = models.ForeignKey("clinic.Chair", null=True, blank=True, on_delete=models.PROTECT, related_name="appointments",
                              verbose_name=_("chair"))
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


class TreatmentPlan(models.Model):
    """K1a: an optional treatment plan for one patient, in phases, each delivered by one or more of the patient's
    visits. It holds no price and makes no charge: its money is read from its visits (finance.services.visit_money)."""

    person = models.ForeignKey("people.Person", on_delete=models.PROTECT, related_name="treatment_plans")
    title = models.CharField(_("title"), max_length=200)
    request_key = models.CharField(max_length=64, null=True, blank=True, unique=True)  # one page press, saved once
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        verbose_name = _("treatment plan")
        verbose_name_plural = _("treatment plans")

    def __str__(self):
        return self.title


class PlanPhase(models.Model):
    """One phase of a treatment plan. Its status is set by hand only (never by a booking, payment or import)."""

    class Status(models.TextChoices):
        PROPOSED = "proposed", _("Proposed")
        ACCEPTED = "accepted", _("Accepted")
        COMPLETED = "completed", _("Completed")

    plan = models.ForeignKey(TreatmentPlan, on_delete=models.CASCADE, related_name="phases")
    title = models.CharField(_("phase"), max_length=200)
    status = models.CharField(_("status"), max_length=10, choices=Status.choices, default=Status.PROPOSED)
    order = models.PositiveSmallIntegerField(default=0)
    request_key = models.CharField(max_length=64, null=True, blank=True, unique=True)  # one "+ Phase" press, saved once

    class Meta:
        ordering = ["order", "id"]
        verbose_name = _("plan phase")
        verbose_name_plural = _("plan phases")

    def __str__(self):
        return self.title


class OrthoNote(models.Model):
    """The orthodontic chart (owner, 2026-12-17): ticked "Orthodontic visit" on Klinika's visit page; one row per visit,
    listed together on the patient's Visits tab."""

    class Appliance(models.TextChoices):
        FIXED = "fixed", _("Fixed braces")
        ALIGNERS = "aligners", _("Aligners")
        REMOVABLE = "removable", _("Removable appliance")
        RETAINER = "retainer", _("Retainer")
        OTHER = "other", _("Other")

    visit = models.OneToOneField(Visit, on_delete=models.CASCADE, related_name="ortho")
    appliance = models.CharField(_("appliance"), max_length=20, choices=Appliance.choices, blank=True)
    upper_wire = models.CharField(_("upper wire / aligner"), max_length=100, blank=True)
    lower_wire = models.CharField(_("lower wire / aligner"), max_length=100, blank=True)
    elastics = models.CharField(_("elastics"), max_length=100, blank=True)
    next_step = models.CharField(_("next step"), max_length=300, blank=True)

    class Meta:
        verbose_name = _("orthodontic note")
        verbose_name_plural = _("orthodontic notes")

    def __str__(self):
        return f"{self.visit} · {self.get_appliance_display() or '—'}"
