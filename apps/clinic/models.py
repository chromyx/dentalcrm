"""Klinika (plan docs/PLAN_KLINIKA.md, 2026-12-09): local walk-in patients registered in seconds, their receipts and doctors.

A Klinika registration is an ordinary patient + a finished visit with its treatment rows + a payment: nothing new to
learn for the rest of the CRM. What is new lives here: the doctors list and the receipt (number, QR link, NIVF).
"""

import secrets

from django.db import models
from django.utils.translation import gettext_lazy as _


class Doctor(models.Model):
    """A name staff pick on the visit and the receipt (no logins for doctors: owner's decision 2026-12-09)."""

    name = models.CharField(_("name"), max_length=80, unique=True)
    active = models.BooleanField(_("active"), default=True)
    order = models.PositiveSmallIntegerField(_("order"), default=0)

    class Meta:
        ordering = ["order", "name"]
        verbose_name = _("doctor")
        verbose_name_plural = _("doctors")

    def __str__(self):
        return self.name


def new_token():
    return secrets.token_urlsafe(24)


class Receipt(models.Model):
    """The receipt of one visit: printed on the 80mm Xprinter or as an A4 invoice. Not the fiscal invoice: that
    still comes from DentalSoft / the fiscal device, and staff can type its NIVF here."""

    visit = models.OneToOneField("visits.Visit", on_delete=models.PROTECT, related_name="receipt")
    year = models.PositiveSmallIntegerField()
    seq = models.PositiveIntegerField()
    # The QR opens /r/<token>/ without a login: long and random, never guessable; never written to the history.
    token = models.CharField(max_length=40, unique=True, default=new_token, editable=False)
    public = models.BooleanField(_("QR link works"), default=True)
    nivf = models.CharField(_("NIVF of the fiscal invoice"), max_length=60, blank=True,
                            help_text=_("From DentalSoft or the fiscal device, if a fiscal invoice was made."))
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-year", "-seq"]
        constraints = [models.UniqueConstraint(fields=["year", "seq"], name="receipt_number_unique")]
        verbose_name = _("receipt")
        verbose_name_plural = _("receipts")

    def __str__(self):
        return self.number

    @property
    def number(self):
        """K2026-0001: K for Klinika, a series of its own so it is never confused with DentalSoft's #0000154."""
        return f"K{self.year}-{self.seq:04d}"
