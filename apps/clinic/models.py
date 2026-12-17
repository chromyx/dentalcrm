"""Klinika (plan docs/PLAN_KLINIKA.md, 2026-12-09): local walk-in patients registered in seconds, their receipts and doctors.

A Klinika registration is an ordinary patient + a finished visit with its treatment rows + a payment: nothing new to
learn for the rest of the CRM. What is new lives here: the doctors list and the receipt (number, QR link, NIVF).
"""

import secrets

from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.core import secrets as crypto
from apps.core.models import ArchivableModel
from apps.core.storage import private_storage


def doctor_of(user):
    """The active doctor this login belongs to, or None."""
    if not getattr(user, "is_authenticated", False):
        return None
    return Doctor.objects.filter(user=user, active=True).first()


class Chair(models.Model):
    """K1b: a treatment chair (room) of the clinic. Two planned appointments never share one at the same time. A chair
    that is no longer used is switched off, never deleted."""

    name = models.CharField(_("name"), max_length=40, unique=True)
    active = models.BooleanField(_("active"), default=True)
    order = models.PositiveSmallIntegerField(_("order"), default=0)

    class Meta:
        ordering = ["order", "name"]
        verbose_name = _("chair")
        verbose_name_plural = _("chairs")

    def __str__(self):
        return self.name


class Doctor(models.Model):
    """A name staff pick on the visit and the receipt. A doctor may have their own login (plan 2026-12-11 Part 3):
    a Staff user linked here lands on their own calendar and finds their own patients."""

    name = models.CharField(_("name"), max_length=80, unique=True)
    user = models.OneToOneField(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                related_name="doctor", verbose_name=_("login"))
    # The doctor's own code for their money on Finances (owner, 2026-12-11), stored hashed like a password.
    code = models.CharField(max_length=128, blank=True, editable=False)
    email = models.EmailField(_("e-mail"), blank=True)  # ID6: told about requests outside their hours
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


class WorkingHours(models.Model):
    """ID6: one block of a doctor's week; two blocks on a day leave a break between them. No rows at all: any time."""

    doctor = models.ForeignKey(Doctor, on_delete=models.CASCADE, related_name="hours")
    weekday = models.PositiveSmallIntegerField()  # 0 = Monday
    start = models.TimeField()
    end = models.TimeField()

    class Meta:
        ordering = ["weekday", "start"]
        verbose_name = _("working hours")
        verbose_name_plural = _("working hours")

    def __str__(self):
        return f"{self.doctor} · {self.weekday + 1} · {self.start:%H:%M}–{self.end:%H:%M}"


class Absence(ArchivableModel):
    """ID6: a doctor away, for whole days or some hours of one day. No reason is kept: it is often about health."""

    doctor = models.ForeignKey(Doctor, on_delete=models.CASCADE, related_name="absences")
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField(db_index=True)  # whole days: the midnight after the last one

    class Meta(ArchivableModel.Meta):
        abstract = False
        ordering = ["starts_at", "id"]
        verbose_name = _("absence")
        verbose_name_plural = _("absences")

    def __str__(self):
        return f"{self.doctor} · {self.when}"

    @property
    def when(self):
        from datetime import time, timedelta

        start, end = timezone.localtime(self.starts_at), timezone.localtime(self.ends_at)
        if start.time() == end.time() == time.min:
            last = end.date() - timedelta(days=1)
            return f"{start:%d.%m}" if start.date() == last else f"{start:%d.%m}–{last:%d.%m}"
        return f"{start:%d.%m %H:%M}–{end:%H:%M}"


class DoctorRequest(models.Model):
    """ID6: an appointment wanted outside the doctor's hours (apps/clinic/hours.py). It is not an appointment until the
    doctor agrees: a new one (in `visit`, or in a new visit), or a new time for `appointment`."""

    doctor = models.ForeignKey(Doctor, on_delete=models.CASCADE, related_name="requests")
    person = models.ForeignKey("people.Person", on_delete=models.CASCADE, related_name="doctor_requests")
    visit = models.ForeignKey("visits.Visit", null=True, blank=True, on_delete=models.CASCADE, related_name="+")
    appointment = models.ForeignKey("visits.Appointment", null=True, blank=True, on_delete=models.CASCADE, related_name="+")
    appointment_version = models.CharField(max_length=32, blank=True)
    starts_at = models.DateTimeField(db_index=True)
    duration_minutes = models.PositiveSmallIntegerField()
    chair = models.ForeignKey(Chair, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    what = models.CharField(max_length=200, blank=True)
    notes = models.CharField(max_length=250, blank=True)
    asked_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    asked_at = models.DateTimeField(auto_now_add=True)
    outcome = models.CharField(max_length=10, blank=True, choices=[
        ("agreed", _("Agreed")), ("declined", _("Declined")), ("withdrawn", _("Withdrawn")),
        ("expired", _("Not answered in time"))])
    answered_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    answered_at = models.DateTimeField(null=True, blank=True)
    by_doctor = models.BooleanField(default=False)  # their own login or code; else an administrator answered for them
    told_at = models.DateTimeField(null=True, blank=True)  # staff told the patient it is not possible

    def __str__(self):
        return f"#{self.person_id} · {self.doctor} · {self.starts_at:%d.%m.%Y %H:%M}"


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
    """The clinic's WhatsApp Business number (Meta's Cloud API) for the automatic messages (N1: switched on in
    Settings → Messages). Only one row exists. Setup steps: docs/PLAN_KLINIKA.md "Automatic WhatsApp reminders"."""

    phone_number_id = models.CharField(_("phone number ID"), max_length=40, blank=True,
                                       help_text=_("From WhatsApp Manager → API setup (a number, not the phone number)."))
    token_encrypted = models.TextField(blank=True)
    # N1: one Meta-approved template per kind of message, created in each language used (sq, it, en)
    wait_template = models.CharField(_("waiting list template"), max_length=100, blank=True)
    confirm_template = models.CharField(_("appointment confirmation template"), max_length=100, default="konfirmim_takimi")
    reminder_template = models.CharField(_("appointment reminder template"), max_length=100, default="kujtese_takimi")
    cancel_template = models.CharField(_("cancelled appointment template"), max_length=100, default="anulim_takimi")
    aftercare_template = models.CharField(_("after-treatment template"), max_length=100, default="pas_trajtimit")
    checkup_template = models.CharField(_("check-up template"), max_length=100, default="kujtese_kontrolli")
    payment_template = models.CharField(_("payment template"), max_length=100, default="kujtese_pagese")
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
        return bool(self.phone_number_id and self.token_encrypted)


class WhatsAppMessage(models.Model):
    """Before N1: one automatic reminder sent (or tried) by WhatsApp. Kept as history; N1 writes `Message`."""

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
    # L2: this clinic's prefix on its scan order codes (e.g. DRM-7K4QX9MB-T). Optional since 2026-12-17: scans are
    # filed by the patient's name; a code, when a lab writes one, still wins.
    scan_prefix = models.CharField(_("prefix of the scan order codes"), max_length=5, blank=True,
                                   help_text=_("Optional: 2 to 5 letters, only if a lab writes order codes."))
    last_error = models.CharField(max_length=300, blank=True)
    last_checked = models.DateTimeField(null=True, blank=True)
    failing_since = models.DateTimeField(null=True, blank=True)  # ID7: the mail server does not answer or refuses us

    def __str__(self):
        return "Lab mailbox"

    @property
    def scans_ready(self):
        return bool(self.senders.strip())  # 2026-12-17: filed by the patient's name; the code prefix is optional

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


class MailTrouble(models.Model):
    """ID7: an e-mail of the lab mailbox that fails while it is read. It stays unread there and is tried again every 5
    minutes; here a person sees it. Closed by itself when it works, or by a person who handled it in the mailbox."""

    identity = models.CharField(max_length=300, unique=True)  # its Message-ID, else the hash of its bytes
    sender = models.CharField(max_length=200, blank=True)
    subject = models.CharField(max_length=300, blank=True)
    error = models.CharField(max_length=100)  # the kind of error only
    mentions = models.JSONField(null=True, blank=True)  # scan orders it names (scans.mentions); None: not read yet
    tries = models.PositiveIntegerField(default=1)
    first_at = models.DateTimeField(auto_now_add=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    closed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    def __str__(self):
        return f"#{self.pk} · {self.error}"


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


class ScanOrder(models.Model):
    """L2: a scan or X-ray asked from the lab for one visit, by its opaque code. Since 2026-12-17 (owner: the labs will
    not write codes) a scan e-mail without a code is filed by the patient's name, through an order made for it then
    (visit: the patient's latest, or none for a new patient). Cancelled orders file nothing."""

    class Status(models.TextChoices):
        OPEN = "open", _("Waiting for the scan")
        RECEIVED = "received", _("Scan received")
        CANCELLED = "cancelled", _("Cancelled")

    code = models.CharField(_("order code"), max_length=24, unique=True, editable=False)
    person = models.ForeignKey("people.Person", on_delete=models.PROTECT, related_name="scan_orders")
    visit = models.ForeignKey("visits.Visit", null=True, blank=True, on_delete=models.PROTECT, related_name="scan_orders")
    doctor = models.ForeignKey(Doctor, null=True, blank=True, on_delete=models.PROTECT, related_name="scan_orders")
    status = models.CharField(_("status"), max_length=10, choices=Status.choices, default=Status.OPEN)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ["-created_at", "-pk"]
        verbose_name = _("scan order")
        verbose_name_plural = _("scan orders")

    def __str__(self):
        return self.code


class ScanIntake(models.Model):
    """L2: one scan e-mail (its Message-ID and attachment contents, handled once), the original kept privately. Filed
    from the verified scan source by an exact, open order code of this clinic or by the one patient named in it
    (2026-12-17); otherwise it waits with the reason until a person links it. Never a bill, a charge or a finished visit."""

    class Status(models.TextChoices):
        FILED = "filed", _("Filed")
        REVIEW = "review", _("To check")
        DISMISSED = "dismissed", _("Set aside")

    REASONS = {
        "source": _("Not from the verified scan address."),
        "off": _("Scan orders are not set up (Settings → Lab mailbox)."),
        "nocode": _("No order code in the e-mail."),
        "names": _("More than one patient has this name: link it to the right one."),
        "noname": _("No patient's name found in the subject: link it to the patient."),
        "codes": _("More than one order code in the e-mail."),
        "badcode": _("The order code is not valid (mistyped?)."),
        "clinic": _("The order code is another clinic's."),
        "unknown": _("No order has this code."),
        "cancelled": _("The order was cancelled."),
        "received": _("The order already received its scan."),
        "type": _("No file that can be kept (PDF, JPEG or PNG)."),
        "known": _("This file is already on a chart: check it before it is filed again."),
        "incomplete": _("A file was cut off or is damaged: ask the lab to send it again with the same code."),
        "resent": _("The same e-mail came again with other attachments."),
        "noid": _("The e-mail has no Message-ID: check it before it is filed."),
        "unlinked": _("The link was undone: choose the right order."),
    }

    message_id = models.CharField(max_length=300)
    content_hash = models.CharField(max_length=64, blank=True)
    sender = models.CharField(max_length=200, blank=True)
    subject = models.CharField(max_length=300, blank=True)
    original = models.FileField(storage=private_storage, upload_to="lab-mail/", blank=True)  # the e-mail, byte for byte
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.REVIEW)
    reason = models.CharField(max_length=20, blank=True)
    detail = models.CharField(max_length=300, blank=True)  # the code or file concerned, never patient data
    files = models.PositiveSmallIntegerField(default=0)  # how many files can be looked at while it waits
    mentions = models.JSONField(null=True, blank=True)  # scan orders it names (scans.mentions); None: not read yet
    order = models.ForeignKey(ScanOrder, null=True, blank=True, on_delete=models.PROTECT, related_name="intakes")
    documents = models.ManyToManyField("documents.Document", blank=True, related_name="+")
    seen_at = models.DateTimeField(null=True, blank=True)  # the order's doctor opened it (the notice shows until then)
    received_at = models.DateTimeField(auto_now_add=True)
    resolved_at = models.DateTimeField(null=True, blank=True)
    resolved_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ["-received_at", "-pk"]
        constraints = [models.UniqueConstraint(fields=["message_id", "content_hash"], name="one_scan_per_mail_content")]
        verbose_name = _("lab scan received")
        verbose_name_plural = _("lab scans received")

    def __str__(self):
        return f"#{self.pk}"  # in the history: never the subject, it may name an Owner-only patient

    @property
    def reason_text(self):
        return self.REASONS.get(self.reason, "")

    @property
    def file_numbers(self):
        return range(1, self.files + 1)


# ---------- N1: automatic messages to patients ----------

class MessagingSettings(models.Model):
    """Settings → Messages (Owner): what the CRM sends by itself, on which channels, when and how often it retries.
    Only one row; everything is off until switched on. Real sending also needs MESSAGES_LIVE=true on the server:
    without it every channel is the test channel and no message leaves the CRM."""

    quote_tasks = models.BooleanField(_("Pro: reception follow-ups 7 and 30 days after a quotation"), default=False)
    active = models.BooleanField(_("automatic messages are on"), default=False)
    confirm = models.BooleanField(_("confirm each appointment when it is booked or moved"), default=True)
    reminder_hours = models.PositiveSmallIntegerField(_("reminder, hours before the appointment"), default=24,
                                                      help_text=_("0 = no reminder."))
    reminder2_hours = models.PositiveSmallIntegerField(_("second reminder, hours before"), default=0,
                                                       help_text=_("0 = none. For example 2."))
    cancel_notice = models.BooleanField(_("tell the patient when an appointment they were told about is cancelled"),
                                        default=True)
    aftercare_days = models.PositiveSmallIntegerField(_("after treatment, a message this many days later"), default=0,
                                                      help_text=_("0 = none."))
    checkups = models.BooleanField(_("check-up reminders set in Klinika"), default=True)
    checkup_months = models.PositiveSmallIntegerField(
        _("recurring check-up, months after the last finished visit"), default=0,
        help_text=_("0 = only the check-ups set in Klinika. Never while the patient has a planned appointment."))
    payments = models.BooleanField(_("payment reminders on the “pays the rest by” date"), default=True)
    whatsapp = models.BooleanField("WhatsApp", default=False)
    sms = models.BooleanField("SMS", default=False)
    email = models.BooleanField(_("e-mail"), default=False)
    fallback = models.BooleanField(_("if a channel surely failed, use another channel the patient agreed to"),
                                   default=True)
    sms_provider = models.CharField(_("SMS provider"), max_length=20, default="test", choices=[("test", _("Test only"))],
                                    help_text=_("A real SMS provider is chosen by the owner and added later."))
    send_from = models.TimeField(_("send from"), default="09:00")
    send_until = models.TimeField(_("send until"), default="20:00")
    time_zone = models.CharField(_("time zone"), max_length=40, default="Europe/Tirane")
    max_tries = models.PositiveSmallIntegerField(_("tries per channel"), default=3,
                                                 validators=[MinValueValidator(1), MaxValueValidator(10)])
    retry_minutes = models.PositiveSmallIntegerField(_("first retry after (minutes)"), default=15,
                                                     validators=[MinValueValidator(1)],
                                                     help_text=_("Each further retry waits twice as long."))
    clinic_key = models.CharField(max_length=32, default=new_token, editable=False)  # this clinic in providers' keys

    def __str__(self):
        return str(_("Messages"))

    @classmethod
    def get(cls):
        obj, _created = cls.objects.get_or_create(pk=1)
        return obj

    @property
    def channels(self):
        return [c for c in Message.Channel.values if getattr(self, c)]


class Message(models.Model):
    """N1: one automatic message for one deadline. `key` says what it is for (the appointment and its time, the visit,
    the reminder…), so the same deadline is never planned twice; a moved appointment gets a new key and the old
    message is cancelled. Checked again just before it goes; a message whose result is not known is never sent again
    by itself."""

    class Kind(models.TextChoices):
        WAIT = "wait", _("Earlier appointment")
        CONFIRM = "confirm", _("Appointment confirmation")
        REMINDER = "reminder", _("Appointment reminder")
        CANCEL = "cancel", _("Appointment cancelled")
        AFTERCARE = "aftercare", _("After treatment")
        CHECKUP = "checkup", _("Check-up")
        PAYMENT = "payment", _("Payment reminder")

    class Channel(models.TextChoices):
        WHATSAPP = "whatsapp", "WhatsApp"
        SMS = "sms", "SMS"
        EMAIL = "email", _("e-mail")

    class Status(models.TextChoices):
        PENDING = "pending", _("Waiting")
        SENDING = "sending", _("Sending")
        SENT = "sent", _("Accepted by the provider")
        DELIVERED = "delivered", _("Delivered")
        FAILED = "failed", _("Failed")
        UNKNOWN = "unknown", _("Result unknown")
        CANCELLED = "cancelled", _("Cancelled")

    class Reason(models.TextChoices):
        OFF = "off", _("switched off")
        ARCHIVED = "archived", _("patient archived")
        CONSENT = "consent", _("no consent or no contact")
        LATE = "late", _("too late")
        CANCELLED = "cancelled", _("appointment cancelled")
        MOVED = "moved", _("appointment moved")
        OVER = "over", _("appointment over")
        DUPLICATE = "duplicate", _("another appointment the same day")
        PAID = "paid", _("nothing left to pay")
        CLOSED = "closed", _("reminder closed")
        STAFF = "staff", _("cancelled by staff")
        STOPPED = "stopped", _("stopped while sending")
        GONE = "gone", _("no longer needed")

    key = models.CharField(max_length=120, unique=True)
    kind = models.CharField(_("kind"), max_length=10, choices=Kind.choices)
    # a patient is archived, never deleted; only sample data is deleted, and its messages with it
    person = models.ForeignKey("people.Person", on_delete=models.CASCADE, related_name="messages")
    appointment = models.ForeignKey("visits.Appointment", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    visit = models.ForeignKey("visits.Visit", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    follow_up = models.ForeignKey("people.FollowUp", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    due_at = models.DateTimeField(_("due"), db_index=True)
    expires_at = models.DateTimeField(_("not after"))
    status = models.CharField(_("status"), max_length=10, choices=Status.choices, default=Status.PENDING, db_index=True)
    reason = models.CharField(max_length=10, choices=Reason.choices, blank=True)
    channel = models.CharField(_("channel"), max_length=10, choices=Channel.choices, blank=True)
    language = models.CharField(max_length=2, blank=True)
    to = models.CharField(max_length=200, blank=True)
    text = models.TextField(blank=True)  # as sent: name, clinic, date and time or amount; never treatments
    tries = models.PositiveSmallIntegerField(default=0)  # on the current channel
    retried_at = models.DateTimeField(null=True, blank=True)  # "Try again" by staff: earlier failed channels may be tried
    next_try_at = models.DateTimeField(null=True, blank=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    provider_id = models.CharField(max_length=120, blank=True)
    error = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["due_at", "pk"]
        verbose_name = _("message")
        verbose_name_plural = _("messages")

    def __str__(self):
        return f"{self.get_kind_display()} · {self.due_at:%d.%m %H:%M}"


class MessageAttempt(models.Model):
    """One try to hand a message to a provider: the delivery history staff review."""

    message = models.ForeignKey(Message, on_delete=models.CASCADE, related_name="attempts")
    at = models.DateTimeField(auto_now_add=True)
    channel = models.CharField(max_length=10)
    provider = models.CharField(max_length=20)  # test, meta, smtp
    result = models.CharField(max_length=10)  # sent, retry, failed, unknown
    provider_id = models.CharField(max_length=120, blank=True)
    error = models.CharField(max_length=300, blank=True)

    class Meta:
        ordering = ["at", "pk"]


class WhatsAppReceipt(models.Model):
    """ID5: a signed Meta receipt until it is applied to its message: it may arrive before the send's answer, which
    carries the ID. The number only as messaging.number_key; a receipt that never finds its message is deleted."""
    provider_id = models.CharField(max_length=120)
    recipient = models.CharField(max_length=64)
    delivered = models.BooleanField()  # False: failed
    received_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["provider_id", "recipient", "delivered"], name="one_receipt")]

    def __str__(self):
        return f"{'delivered' if self.delivered else 'failed'} · {self.received_at:%d.%m.%Y %H:%M}"


class WhatsAppReply(models.Model):
    """Inbound intent only. Never store raw chat text or change an appointment here."""
    provider_id = models.CharField(max_length=255, unique=True)
    blocked_number = models.CharField(max_length=64, blank=True, db_index=True)
    sender_encrypted = models.TextField(blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    original = models.ForeignKey(Message, null=True, on_delete=models.SET_NULL, related_name="replies")
    intent = models.CharField(max_length=12, choices=[
        ("confirm", "Confirm"), ("reschedule", "Reschedule"), ("review", "Review")])
    received_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.intent} · {self.received_at:%d.%m.%Y %H:%M}"


class ReceptionTask(models.Model):
    """One open scheduling request per patient and original slot, even after multiple replies."""
    appointment = models.ForeignKey("visits.Appointment", on_delete=models.CASCADE)
    person = models.ForeignKey("people.Person", on_delete=models.CASCADE)
    original_start = models.DateTimeField()
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    due_at = models.DateTimeField(db_index=True)
    proposed_at = models.DateTimeField(null=True)
    revision = models.PositiveIntegerField(default=0)
    closed_at = models.DateTimeField(null=True)
    outcome = models.CharField(max_length=16, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["appointment", "person", "original_start"],
                        condition=models.Q(closed_at__isnull=True), name="one_open_reception_slot")]

    def __str__(self):
        return f"#{self.person_id} · {self.original_start:%d.%m.%Y %H:%M}"


class ReceptionEvent(models.Model):
    task = models.ForeignKey(ReceptionTask, related_name="events", on_delete=models.CASCADE)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    at = models.DateTimeField(auto_now_add=True)
    action = models.CharField(max_length=16)
    target = models.DateTimeField(null=True)
    reply = models.OneToOneField(WhatsAppReply, null=True, on_delete=models.SET_NULL)



class WaitEntry(models.Model):
    person = models.ForeignKey("people.Person", on_delete=models.CASCADE)
    doctor = models.ForeignKey(Doctor, on_delete=models.CASCADE)
    minutes = models.PositiveIntegerField()
    until = models.DateField()
    joined = models.DateTimeField(auto_now_add=True)
    active = models.BooleanField(default=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["person", "doctor"], condition=models.Q(active=True),
                                                name="one_wait_per_doctor")]

    def __str__(self):
        return f"#{self.person_id} · {self.doctor}"


class WaitOffer(models.Model):
    entry = models.ForeignKey(WaitEntry, on_delete=models.CASCADE)
    source = models.ForeignKey("visits.Appointment", on_delete=models.CASCADE, related_name="+")
    start = models.DateTimeField()
    created = models.DateTimeField()
    expires = models.DateTimeField()
    outcome = models.CharField(max_length=12, blank=True)
    booked = models.OneToOneField("visits.Appointment", null=True, on_delete=models.SET_NULL, related_name="+")
    handled_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["source", "start", "entry"], name="wait_once"),
            models.UniqueConstraint(fields=["source"], condition=models.Q(outcome=""), name="one_offer_per_slot"),
            models.UniqueConstraint(fields=["entry"], condition=models.Q(outcome=""), name="one_offer_per_entry"),
        ]

    def __str__(self):
        return f"#{self.entry.person_id} · {self.start:%d.%m.%Y %H:%M}"


class QuoteTask(models.Model):
    version = models.ForeignKey("quotations.QuotationVersion", on_delete=models.CASCADE, related_name="reception_tasks")
    day = models.PositiveSmallIntegerField()
    channel = models.CharField(max_length=12)
    due = models.DateField(db_index=True)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    outcome = models.CharField(max_length=20, blank=True)
    closed_at = models.DateTimeField(null=True)
    revision = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["version", "day"], name="one_task_per_quote_day")]

    def __str__(self):
        return f"{self.version.display_ref} · {self.day}"
