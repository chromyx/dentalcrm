"""Klinika (plan docs/PLAN_KLINIKA.md, 2026-12-09): local walk-in patients registered in seconds, their receipts and doctors.

A Klinika registration is an ordinary patient + a finished visit with its treatment rows + a payment: nothing new to
learn for the rest of the CRM. What is new lives here: the doctors list and the receipt (number, QR link, NIVF).
"""

import secrets

from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.core import secrets as crypto


def doctor_of(user):
    """The active doctor this login belongs to, or None."""
    if not getattr(user, "is_authenticated", False):
        return None
    return Doctor.objects.filter(user=user, active=True).first()


class Doctor(models.Model):
    """A name staff pick on the visit and the receipt. A doctor may have their own login (plan 2026-12-11 Part 3):
    a Staff user linked here lands on their own calendar and finds their own patients."""

    name = models.CharField(_("name"), max_length=80, unique=True)
    user = models.OneToOneField(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                related_name="doctor", verbose_name=_("login"))
    # The doctor's own code for their money on Finances (owner, 2026-12-11), stored hashed like a password.
    code = models.CharField(max_length=128, blank=True, editable=False)
    active = models.BooleanField(_("active"), default=True)
    order = models.PositiveSmallIntegerField(_("order"), default=0)

    class Meta:
        ordering = ["order", "name"]
        verbose_name = _("doctor")
        verbose_name_plural = _("doctors")

    def __str__(self):
        return self.name

    def set_code(self, code):
        self.code = make_password(code) if code else ""

    @classmethod
    def by_code(cls, code):
        """The active doctor with this code, or None."""
        code = (code or "").strip()
        if not code:
            return None
        return next((d for d in cls.objects.filter(active=True).exclude(code="") if check_password(code, d.code)), None)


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
    nivf = models.CharField(_("NIVF of the fiscal invoice"), max_length=60, blank=True)
    pay_by = models.DateField(_("pays the rest by"), null=True, blank=True)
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


class WhatsAppSettings(models.Model):
    """The clinic's WhatsApp Business number (Meta's Cloud API) that sends the automatic Klinika reminders.
    Only one row exists. Setup steps: docs/PLAN_KLINIKA.md "Automatic WhatsApp reminders"."""

    active = models.BooleanField(_("automatic reminders are on"), default=False)
    phone_number_id = models.CharField(_("phone number ID"), max_length=40, blank=True,
                                       help_text=_("From WhatsApp Manager → API setup (a number, not the phone number)."))
    token_encrypted = models.TextField(blank=True)
    checkup_template = models.CharField(_("check-up template"), max_length=100, default="kujtese_kontrolli")
    payment_template = models.CharField(_("payment template"), max_length=100, default="kujtese_pagese")
    language = models.CharField(_("template language"), max_length=10, default="sq")
    last_error = models.CharField(max_length=300, blank=True)
    last_error_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return "WhatsApp"

    @classmethod
    def get(cls):
        obj, _created = cls.objects.get_or_create(pk=1)
        return obj

    @property
    def token(self):
        return crypto.decrypt(self.token_encrypted) if self.token_encrypted else ""

    @property
    def ready(self):
        return bool(self.active and self.phone_number_id and self.token_encrypted)


class WhatsAppMessage(models.Model):
    """One automatic reminder sent (or tried) by WhatsApp. One per follow-up, so nobody gets the same reminder twice."""

    follow_up = models.OneToOneField("people.FollowUp", on_delete=models.CASCADE, related_name="whatsapp_message")
    phone = models.CharField(max_length=20)
    template = models.CharField(max_length=100)
    ok = models.BooleanField(default=False)
    message_id = models.CharField(max_length=120, blank=True)
    error = models.CharField(max_length=300, blank=True)
    tries = models.PositiveSmallIntegerField(default=0)
    sent_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-sent_at"]

    def __str__(self):
        return f"{self.template} → {self.phone}"


class LabMailbox(models.Model):
    """1.5 (PLAN_LAB_EMAIL.md): the mailbox only the dental lab writes to. Every 5 minutes the CRM reads it (IMAP) and
    files each scan or cephalometry on the patient named in the subject. Only one row; off until set up."""

    active = models.BooleanField(_("read the lab mailbox"), default=False)
    host = models.CharField(_("IMAP server"), max_length=120, default="imap.gmail.com")
    username = models.CharField(_("e-mail address"), max_length=200, blank=True)
    password_encrypted = models.TextField(blank=True)
    senders = models.CharField(_("the lab's addresses"), max_length=500, blank=True,
                               help_text=_("Only mail from these addresses is used, separated by commas."))
    # L1 automatic lab bills: the supplier source, apart from the scan senders. Off until both are filled.
    bill_senders = models.CharField(_("addresses that send the lab's bills"), max_length=500, blank=True,
                                    help_text=_("Bills are read only from these addresses (checked by the mail server), "
                                                "separated by commas. Empty: no bill is saved by itself."))
    bill_supplier = models.CharField(_("supplier name on the bills"), max_length=120, blank=True,
                                     help_text=_("As printed on the bill. A bill that does not name it waits for a check."))
    trusted_receiver = models.CharField(_("receiving mail server"), max_length=120, default="mx.google.com", blank=True,
                                        help_text=_("The server that checks the lab's mail (its name in "
                                                    "Authentication-Results). Gmail: mx.google.com."))
    last_error = models.CharField(max_length=300, blank=True)
    last_checked = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return "Lab mailbox"

    @property
    def bills_ready(self):
        return bool(self.bill_senders.strip() and self.bill_supplier.strip())

    def bill_sender(self, address):
        return address.strip().lower() in {s.strip().lower() for s in self.bill_senders.split(",") if s.strip()}

    @classmethod
    def get(cls):
        obj, _created = cls.objects.get_or_create(pk=1)
        return obj

    @property
    def password(self):
        return crypto.decrypt(self.password_encrypted) if self.password_encrypted else ""

    @property
    def ready(self):
        return bool(self.active and self.host and self.username and self.password_encrypted
                    and (self.senders.strip() or self.bills_ready))

    def allowed(self, address):
        return address.strip().lower() in {s.strip().lower() for s in self.senders.split(",") if s.strip()}


class LabMessage(models.Model):
    """One e-mail from the lab, handled once (its Message-ID), so reading the mailbox twice never files twice."""

    message_id = models.CharField(max_length=300, unique=True)
    subject = models.CharField(max_length=300, blank=True)
    person = models.ForeignKey("people.Person", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    new_file = models.BooleanField(default=False, help_text="No patient had this name: a new file was opened.")
    files = models.PositiveSmallIntegerField(default=0)
    links = models.PositiveSmallIntegerField(default=0)
    skipped = models.CharField(max_length=300, blank=True,
                               help_text="Files Documents cannot keep yet (3D scans: STL, DICOM…): open the lab's e-mail.")
    received_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-received_at"]

    def __str__(self):
        return self.subject
