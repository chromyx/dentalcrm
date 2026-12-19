"""Money linked to a patient: payments (C1) and costs (C2). Financing (C3) will live here too.

Costs are kept in clearly separate groups (spec §18: "ad cost ≠ patient travel expense"):
getting the patient (the lead / ad cost), travel and stay, and clinic costs such as X-rays.
Every payment and cost keeps its euro value frozen with the exchange rate of its day (spec §13), so reports
never change when the rate changes. The price a patient pays comes from their visits (or the accepted preventiv):
there is no separate "charges" table.
"""

from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import connection, models, transaction
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from django.utils.translation import pgettext_lazy

from apps.core.models import ArchivableModel, ExchangeRate, SampleDataMixin
from apps.core.money import Currency, PaymentCurrency
from apps.core.storage import private_storage


def to_eur(amount, currency, rate=None):
    """(euro value, rate used). Lek is converted with the given rate or today's rate; euros stay as they are."""
    if amount is None:
        return None, None
    if currency == "EUR":
        return Decimal(amount).quantize(Decimal("0.01")), None
    if currency != "ALL":  # F1: no EUR rate is kept for dollars; never guess one (the euro value stays empty)
        raise ValidationError(_("No euro rate is kept for %(currency)s.") % {"currency": currency})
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
        if getattr(self, "keep_frozen_eur", False):  # F1b: a correction keeps its original's euro value
            return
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
        REVERSAL = "reversal", _("Correction (reversal)")  # F1b: only support posts it (ledger.correct)

    class Status(models.TextChoices):
        PAID = "paid", pgettext_lazy("payment status", "Paid")
        EXPECTED = "expected", _("To be paid at the next visit")
        # B2: credit the patient brought from the previous program (people.importer): the patient's credit, never
        # money received (every count of received money reads only PAID)
        OPENING = "opening", _("Credit from the previous program")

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
    currency = models.CharField(_("currency"), max_length=3, choices=PaymentCurrency.choices, default=Currency.EUR)
    date = models.DateField(_("date"), default=timezone.localdate)
    method = models.CharField(_("how they paid"), max_length=10, choices=Method.choices, default=Method.CASH)
    visit = models.ForeignKey("visits.Visit", null=True, blank=True, on_delete=models.SET_NULL, related_name="payments",
                              verbose_name=_("visit"))
    # One press of "pay" (K04): the page sends the same key again when the answer was lost, so it is saved once.
    request_key = models.CharField(max_length=64, null=True, blank=True, unique=True, editable=False)
    # Q1 closure: the visit that keyed page asked for (0 = none, credit), so a retry is compared with what was asked,
    # not with where the money landed (a fully paid visit leaves it as credit). Null: older rows, not recorded.
    request_visit = models.PositiveIntegerField(null=True, blank=True, editable=False)
    note = models.CharField(_("note"), max_length=200, blank=True)
    # F1 (apps/finance/ledger.py), frozen when posted: what counts on the visit, in the visit's currency; the part of
    # this payment used for it, in this payment's currency (the rest is the patient's credit); the confirmed rate
    # (visit currency per 1 unit of this payment). Empty on older rows: same currency = the whole amount, as before.
    applied_amount = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True, editable=False)
    applied_from = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True, editable=False)
    applied_rate = models.DecimalField(max_digits=14, decimal_places=6, null=True, blank=True, editable=False)
    # F1: a return of unused credit points at the payment the credit came from
    refund_of = models.ForeignKey("self", null=True, blank=True, on_delete=models.PROTECT, related_name="returns",
                                  editable=False)
    # F1b, support only (ledger.correct / ledger.refund_service): the payment a reversal or replacement corrects, and
    # the reason with who approved it. The original row is never changed.
    corrects = models.ForeignKey("self", null=True, blank=True, on_delete=models.PROTECT, related_name="corrections",
                                 editable=False)
    reason = models.CharField(max_length=300, blank=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-date", "-id"]
        verbose_name = _("payment")
        verbose_name_plural = _("payments")

    def __str__(self):
        return f"{self.get_kind_display()} {self.amount} {self.currency}"

    def save(self, *args, **kwargs):
        """F1: a closed day never changes (owner, 2026-12-13): no payment is added to it, moved into or out of it.
        F1c: nor into an open day behind the last close (closed_days). Only received money counts: "to be paid at the
        next visit" (EXPECTED) never was in a close, so it can still be marked paid today."""
        if self.pk and list(kwargs.get("update_fields") or ()) == ["person"]:
            return super().save(*args, **kwargs)  # K1b merge: only whose it is; the day's money never changes
        with transaction.atomic():
            days = {models.DateField().to_python(self.date)} if self.status == self.Status.PAID else set()
            if self.pk:
                days |= set(type(self).all_objects.filter(pk=self.pk, status=self.Status.PAID)
                            .values_list("date", flat=True))
            lock_days(days)  # waits for a close of the same day; the close waits for this save (F1b review)
            if closed_days(days):
                raise ValidationError(_("That day is closed: its payments can no longer change."))
            super().save(*args, **kwargs)

    @property
    def signed_eur(self):
        """Euro value counted in the balance: refunds count negative; a payment still to be made counts nothing."""
        if self.status == self.Status.EXPECTED:
            return Decimal("0")
        value = self.amount_eur or Decimal("0")
        return -value if self.kind in self.NEGATIVE else value

    @property
    def signed_amount(self):
        """F1c: the amount in its own currency as counted in Received, the CSV and the day close (refunds and
        support's reversals minus; a payment still to be made counts nothing). Never converted, never zero for want
        of a rate."""
        if self.status == self.Status.EXPECTED:
            return Decimal("0")
        return -self.amount if self.kind in self.NEGATIVE else self.amount

    @property
    def is_negative(self):
        return self.kind in self.NEGATIVE

    @property
    def number(self):
        return f"R{self.date:%Y}-{self.pk:05d}"


Payment.NEGATIVE = (Payment.Kind.REFUND, Payment.Kind.REVERSAL)  # money that counts minus

DAY_LOCK = 0x4B46  # namespace of the per-day advisory locks (F1b)


def closed_days(days):
    """F1c: the days no payment or cash cost may be written on: a closed day, or an open day between the first and
    the last close (a later close already carried the drawer on; a row there would be skipped). Days before the first
    close are the history before the drawer started (the safe start): imports of old payments keep working there."""
    span = DayClose.objects.aggregate(first=models.Min(models.functions.Coalesce("period_start", "day")),
                                      last=models.Max("day"))
    return {d for d in days if span["first"] and span["first"] <= d <= span["last"]}


def lock_days(days):
    """Hold, until the transaction ends, PostgreSQL's lock for each local day: a day close and every payment written
    on that day take it, so a close never misses a payment committed while it counts."""
    with connection.cursor() as cursor:
        for day in sorted(d for d in days if d):
            cursor.execute("SELECT pg_advisory_xact_lock(%s, %s)", [DAY_LOCK, day.toordinal()])


BILL_LOCK = 0x4C42  # namespace of the per-supplier advisory locks (L1 lab bills)
MAIL_LOCK = 0x4C4D  # namespace of the per-Message-ID advisory locks (L1 lab bills)


def lock_message(message_id):
    """Hold, until the transaction ends, the lock of one Message-ID: two deliveries with the same Message-ID (the same
    e-mail twice, or two different bills reusing it) are looked at one after the other, never both as the first."""
    import zlib

    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(%s, %s)", [MAIL_LOCK, zlib.crc32(message_id.encode()) - 2**31])


def lock_supplier(key):
    """Hold, until the transaction ends, the lock of one supplier's bills: matching a bill's lines and saving it happen
    under it, so two bills (automatic or by hand) never both take the same job as new or link the same cost."""
    import zlib

    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(%s, %s)", [BILL_LOCK, zlib.crc32(key.encode()) - 2**31])


class CostMethod(models.TextChoices):
    """F1c: how the clinic paid a cost. Empty = not recorded (every older cost): never in the cash drawer."""

    CASH = "cash", _("Cash from the drawer")
    CARD = "card", _("Card")
    TRANSFER = "transfer", _("Bank transfer")
    OTHER = "other", _("Other")


class DrawerMixin(models.Model):
    """F1c: a cost leaves the day's cash drawer only when it was paid in cash by the clinic, chosen on purpose, and is
    not archived; it counts once, on its date (ledger.day_totals). On a closed day such a cost is never added, changed,
    moved or archived (the close keeps what it counted)."""

    method = models.CharField(_("paid with"), max_length=10, choices=CostMethod.choices, blank=True,
                              help_text=_("Only “Cash from the drawer” is taken out of the day's cash. Leave empty if not known."))
    # L1: the day the money went out, apart from the day of the work (`date`). Empty on older rows: their own date.
    paid_on = models.DateField(_("paid on"), null=True, blank=True)
    due_date = models.DateField(_("due date"), null=True, blank=True)
    # L1: one press of "Save" (a double press or a lost answer saves the cost once)
    request_key = models.CharField(max_length=64, null=True, blank=True, unique=True, editable=False)

    class Meta:
        abstract = True

    def paid_by_clinic(self):
        return True

    @property
    def drawer_day(self):
        return models.DateField().to_python(self.paid_on or self.date)

    def drawer_state(self):
        """(day paid, amount, currency) when this row takes cash out of the drawer, else None."""
        if self.method == CostMethod.CASH and self.archived_at is None and self.paid_by_clinic():
            return self.drawer_day, self.amount, self.currency
        return None

    def _drawer_check(self):
        old = type(self).all_objects.filter(pk=self.pk).first() if self.pk else None
        before, after = old.drawer_state() if old else None, self.drawer_state()
        if before == after:  # notes, receipt, supplier…: the drawer does not change
            return set()
        days = {state[0] for state in (before, after) if state}
        if closed_days(days):
            raise ValidationError(_("That day is closed: its cash can no longer change. Record the correction on an open day."))
        return days

    # L1 review: what a supplier's bill was reconciled against (Expense: category, paid_by; ClinicCost: kind)
    ON_BILL = ("amount", "currency", "supplier", "reference", "category", "paid_by", "kind")

    def _bill_check(self, old):
        """A cost on a confirmed supplier bill keeps what the bill was reconciled against, and is never cancelled or
        archived: the bill's lines would no longer add up. Whether and when it was paid (status, day, method) may
        change. shortcut: no correction flow yet (unlink with a reason); a wrong bill is corrected by support."""
        if not (old and old.invoice_id):
            return
        changed = [f for f in self.ON_BILL if hasattr(old, f) and getattr(old, f) != getattr(self, f)]
        if changed or (self.status == "cancelled" != old.status) or (self.archived_at and not old.archived_at):
            raise ValidationError(_("This cost is on the supplier's bill %(bill)s: its amount, currency, supplier, "
                                    "reference and type stay as reconciled, and it is not cancelled or archived. Only "
                                    "whether and when it was paid can change.") % {"bill": old.invoice})

    def clean(self):
        super().clean()
        if self.pk:
            self._bill_check(type(self).all_objects.filter(pk=self.pk).first())
        if self.date and self.amount is not None:
            self._drawer_check()  # the form says it before saving; save checks again under the day's lock

    def save(self, *args, **kwargs):
        with transaction.atomic():
            # locked: a bill confirmed at the same moment links this row either before this save (checked) or after it
            old = type(self).all_objects.select_for_update().filter(pk=self.pk).first() if self.pk else None
            self._bill_check(old)
            if old and old.invoice_id:
                self.invoice_id = old.invoice_id  # a page opened before the bill was confirmed never unlinks it
            if old and old.status != "paid" and self.status == "paid" and not self.paid_on:
                self.paid_on = timezone.localdate()  # L1: paid later = paid today, never the day of the work
            days = {state[0] for state in (self.drawer_state(), old and old.drawer_state()) if state}
            lock_days(days)  # the same lock as payments and the close
            self._drawer_check()
            super().save(*args, **kwargs)


def drawer_costs():
    """L1: the costs that took cash from the drawer, each with `drawer_day` (the day paid, else its own date)."""
    from django.db.models.functions import Coalesce

    day = Coalesce("paid_on", "date")
    return (Expense.objects.filter(method=CostMethod.CASH, status=Expense.Status.PAID, paid_by=Expense.PaidBy.CLINIC)
            .annotate(paid_day=day),
            ClinicCost.objects.filter(method=CostMethod.CASH, status=CostStatus.PAID).annotate(paid_day=day))


class Expense(ArchivableModel, SampleDataMixin, DrawerMixin, FrozenEuroMixin):
    class Category(models.TextChoices):
        LEAD = "lead", _("Lead / advertising cost")
        FLIGHT = "flight", _("Flight")
        HOTEL = "hotel", _("Hotel")
        TRANSFER = "transfer", _("Transfer / taxi")
        XRAY = "xray", _("X-ray / scan")
        LAB = "lab", _("Dental lab")
        FOOD = "food", _("Food")
        MEDICINE = "medicine", _("Medicines")
        MATERIAL = "material", _("Materials")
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
                "xray": "clinic", "lab": "clinic", "food": "travel", "medicine": "clinic", "material": "clinic",
                "other": "clinic"}

    class Job(models.TextChoices):  # L1: a lab job's progress, apart from its payment
        ORDERED = "ordered", _("Ordered")
        ARRIVED = "arrived", _("Arrived")
        DELIVERED = "delivered", _("Delivered")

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
    reference = models.CharField(_("reference"), max_length=60, blank=True,
                                 help_text=_("e.g. flight FR1234, booking code or the lab's job number"))
    # L1: a lab job (supplier = the lab, reference = its job number, description = the treatment)
    doctor = models.ForeignKey("clinic.Doctor", null=True, blank=True, on_delete=models.PROTECT, related_name="+",
                               verbose_name=_("doctor"))
    job_status = models.CharField(_("job"), max_length=10, choices=Job.choices, blank=True)
    # L1: the line added to the patient's bill on purpose ("Add to the patient's bill"): never a doctor's work
    billed_item = models.OneToOneField("visits.VisitItem", null=True, blank=True, on_delete=models.SET_NULL,
                                       related_name="cost", editable=False)
    invoice = models.ForeignKey("finance.SupplierInvoice", null=True, blank=True, on_delete=models.PROTECT,
                                related_name="expenses", editable=False)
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

    def paid_by_clinic(self):
        return self.status == self.Status.PAID and self.paid_by == self.PaidBy.CLINIC


CostStatus = Expense.Status


class ClinicCost(ArchivableModel, DrawerMixin, FrozenEuroMixin):
    """A cost of the clinic itself, not of one patient: water, electricity, rent, implants and materials (owner,
    2026-12-11)."""

    date = models.DateField(_("date"), default=timezone.localdate)
    kind = models.CharField(_("type"), max_length=60, help_text=_("e.g. Water, Electricity, Implants. Type a new one if it is missing."))
    description = models.CharField(_("description"), max_length=200, blank=True)
    amount = models.DecimalField(_("amount"), max_digits=10, decimal_places=2, validators=[MinValueValidator(0)])
    currency = models.CharField(_("currency"), max_length=3, choices=Currency.choices, default=Currency.ALL)
    status = models.CharField(_("status"), max_length=10, choices=CostStatus.choices, default=CostStatus.PAID, db_index=True)
    supplier = models.CharField(_("supplier"), max_length=120, blank=True)
    reference = models.CharField(_("reference"), max_length=60, blank=True, help_text=_("e.g. the lab's job number"))
    document = models.FileField(_("bill"), storage=private_storage, upload_to="lab-bills/", blank=True,
                                help_text=_("Photo or PDF, up to 15 MB."))
    invoice = models.ForeignKey("finance.SupplierInvoice", null=True, blank=True, on_delete=models.PROTECT,
                                related_name="costs", editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-date", "-id"]
        verbose_name = _("clinic cost")
        verbose_name_plural = _("clinic costs")

    def __str__(self):
        return f"{self.kind} {self.amount} {self.currency}"

    def paid_by_clinic(self):
        return self.status == CostStatus.PAID


class SupplierInvoice(models.Model):
    """L1b: a supplier's bill (the lab's monthly PDF), confirmed once after its lines were matched to the costs already
    recorded (Expense or ClinicCost, linked here) and the new ones created. The total is only compared, never counted:
    the costs are. One per supplier and number, so a bill imported or confirmed twice saves nothing new."""

    supplier = models.CharField(_("supplier"), max_length=120)
    supplier_key = models.CharField(max_length=120, editable=False)  # the supplier as compared: trimmed, lower case
    number = models.CharField(_("invoice number"), max_length=60)
    date = models.DateField(_("date"))
    currency = models.CharField(_("currency"), max_length=3, choices=Currency.choices)
    total = models.DecimalField(_("bill total"), max_digits=12, decimal_places=2, null=True, blank=True)
    document = models.FileField(_("bill"), storage=private_storage, upload_to="lab-bills/", blank=True)
    # L1 automatic bills: the confirmed contents (date, currency, total, each line's reference and amount), so the same
    # supplier and number with other contents is a conflict, never taken as a retry. Empty on older bills.
    content_key = models.CharField(max_length=64, blank=True, editable=False)
    confirmed_at = models.DateTimeField(auto_now_add=True)
    confirmed_by = models.ForeignKey("accounts.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ["-date", "-pk"]
        constraints = [models.UniqueConstraint(fields=["supplier_key", "number"], name="one_invoice_per_supplier_number")]
        verbose_name = _("supplier invoice")
        verbose_name_plural = _("supplier invoices")

    def __str__(self):
        return f"{self.supplier} {self.number}"

    @staticmethod
    def key(supplier):
        return " ".join(supplier.split()).lower()


class BillIntake(models.Model):
    """L1: one lab bill received by e-mail (its Message-ID, handled once). The original is kept privately; the bill is
    saved by itself only when source, fields, total and every line's match are exact, else it waits here with the
    reason and the next step. Never a patient, a scan or a patient's charge."""

    class Status(models.TextChoices):
        SAVED = "saved", _("Saved")
        DUPLICATE = "duplicate", _("Already saved")
        REVIEW = "review", _("To check")
        DISMISSED = "dismissed", _("Set aside")

    REASONS = {
        "source": _("Not from the configured supplier source."),
        "pdf": _("Not one readable PDF bill."),
        "supplier": _("The bill does not name the configured supplier."),
        "clinic": _("The bill is not addressed to this clinic (name or NIPT)."),
        "fields": _("The bill's number, date or total could not be read."),
        "line": _("A line of the bill could not be read."),
        "currency": _("The currency is not clear."),
        "total": _("The lines do not add up to the bill's total."),
        "reference": _("A line has no job reference."),
        "match": _("A line does not match exactly one cost."),
        "billed": _("A job reference is already on another bill."),
        "changed": _("This bill number was already received with other contents."),
        "resent": _("The same e-mail came again with other attachments."),
        "noid": _("The e-mail has no Message-ID: check it before it is saved."),
        "conflict": _("The bill could not be saved as it is."),
    }

    message_id = models.CharField(max_length=300)
    # what the attachments say (their text, else their bytes): the same e-mail again is ignored, the same Message-ID
    # with other contents is kept apart and waits (L1 review)
    content_hash = models.CharField(max_length=64, blank=True)
    sender = models.CharField(max_length=200, blank=True)
    subject = models.CharField(max_length=300, blank=True)
    original = models.FileField(storage=private_storage, upload_to="lab-mail/", blank=True)  # the e-mail, byte for byte
    document = models.FileField(storage=private_storage, upload_to="lab-bills/", blank=True)  # its one PDF bill
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.REVIEW)
    reason = models.CharField(max_length=20, blank=True)
    detail = models.CharField(max_length=300, blank=True)  # the line or number concerned, never patient data
    mentions = models.JSONField(null=True, blank=True)  # scan orders it names (scans.mentions); None: not read yet
    data = models.JSONField(default=dict, blank=True)  # what was read: supplier, number, date, currency, total, lines
    invoice = models.ForeignKey(SupplierInvoice, null=True, blank=True, on_delete=models.PROTECT, related_name="intakes")
    received_at = models.DateTimeField(auto_now_add=True)
    resolved_at = models.DateTimeField(null=True, blank=True)
    resolved_by = models.ForeignKey("accounts.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ["-received_at", "-pk"]
        constraints = [models.UniqueConstraint(fields=["message_id", "content_hash"], name="one_intake_per_mail_content")]
        verbose_name = _("lab bill received")
        verbose_name_plural = _("lab bills received")

    def __str__(self):
        return f"#{self.pk}"  # in the history: never the subject, it may name an Owner-only patient

    @property
    def reason_text(self):
        return self.REASONS.get(self.reason, "")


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

    def archive(self, support=False):
        """F3b: a payment confirmed from a doctor's report is corrected only by support (shell, with history)."""
        if not support and DoctorPaymentReport.objects.filter(payout=self).exists():
            raise ValidationError(_("This payment was confirmed between doctors: only support can correct it."))
        super().archive()


class DoctorPaymentReport(models.Model):
    """F3b: a doctor reports paying another doctor what they owe (one direction and currency). Pending changes
    nothing; the receiving doctor or the Owner confirms it once, which makes exactly one DoctorPayout. The line's
    terms (each source's patient, visit, paid basis, %, amount) are kept at the report and at the confirmation."""

    class Status(models.TextChoices):
        PENDING = "pending", _("Waiting for confirmation")
        CONFIRMED = "confirmed", _("Confirmed")
        WITHDRAWN = "withdrawn", _("Withdrawn")
        REJECTED = "rejected", _("Rejected")

    from_doctor = models.ForeignKey("clinic.Doctor", on_delete=models.PROTECT, related_name="reports_made")
    to_doctor = models.ForeignKey("clinic.Doctor", on_delete=models.PROTECT, related_name="reports_received")
    amount = models.DecimalField(_("amount"), max_digits=10, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))])
    currency = models.CharField(_("currency"), max_length=3, choices=PaymentCurrency.choices)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING, db_index=True)
    due_at_report = models.DecimalField(max_digits=12, decimal_places=2)
    terms = models.JSONField(default=list)  # the line's sources when reported
    confirmed_terms = models.JSONField(null=True, blank=True)
    reported_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    reported_at = models.DateTimeField(auto_now_add=True)
    decided_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="+")
    decided_as = models.CharField(max_length=10, blank=True)  # payer | recipient | owner
    decided_at = models.DateTimeField(null=True, blank=True)
    payout = models.OneToOneField(DoctorPayout, null=True, blank=True, on_delete=models.PROTECT, related_name="report")
    request_key = models.CharField(max_length=64, null=True, blank=True, unique=True, editable=False)
    full_balance = models.BooleanField(default=False, editable=False)  # the amount was left empty: all that was open

    class Meta:
        ordering = ["-reported_at", "-pk"]

    def __str__(self):
        return f"{self.from_doctor} → {self.to_doctor} {self.amount} {self.currency} ({self.status})"


class DoctorAgreement(ArchivableModel):
    """F2b: how one doctor is paid from a date on (Settings → Doctor agreements, Owner only, opt-in). New terms are a
    new row from a later date, so earlier periods keep theirs; a mistake is archived (never once a month it covers is
    closed). Finances → Doctors shows the pay (finance.agreements); no payout or F3 obligation is made from them.
    Owner, 2026-12-16: a doctor gets their own work minus its costs (WORK) or a wage (SALARY), never a percentage.
    The other methods stay only so older rows still read; they are never offered or counted."""

    class Method(models.TextChoices):
        WORK = "work", _("Their own work minus its costs")
        PERCENT = "percent", _("Percentage of the work")
        FIXED_PERCENT = "fixed_percent", _("Fixed monthly amount plus percentage")
        SALARY = "salary", _("Fixed monthly salary only")
        OWN_ALL = "own_all", _("All of their own patients' work")

    class Release(models.TextChoices):
        FULL = "full", _("When the treatment is fully paid")
        PROPORTIONAL = "proportional", _("With each payment, in proportion")

    class Payer(models.TextChoices):
        DOCTOR = "doctor", _("The doctor who did the work")
        CLINIC = "clinic", _("The clinic")

    class Basis(models.TextChoices):
        WORK = "work", _("What the patient paid for the work")
        PAY = "pay", _("The working doctor's pay for it")

    PCT = {"max_digits": 5, "decimal_places": 2, "null": True, "blank": True,
           "validators": [MinValueValidator(0), MaxValueValidator(100)]}

    doctor = models.ForeignKey("clinic.Doctor", on_delete=models.PROTECT, related_name="agreements",
                               verbose_name=_("doctor"))
    valid_from = models.DateField(_("valid from"), help_text=_("Treatments done on or after this day follow it."))
    method = models.CharField(_("pay method"), max_length=15, choices=Method.choices)
    own_pct = models.DecimalField(_("Own patients' work (%)"), **PCT)
    other_pct = models.DecimalField(_("Other doctors' patients' work (%)"), **PCT,
                                    help_text=_("Empty: not agreed. That work is shown for review and earns nothing."))
    fixed_amount = models.DecimalField(_("fixed amount per month"), max_digits=10, decimal_places=2, null=True,
                                       blank=True, validators=[MinValueValidator(0)])
    fixed_currency = models.CharField(_("currency of the fixed amount"), max_length=3, choices=Currency.choices,
                                      blank=True)
    release = models.CharField(_("pay is due"), max_length=12, choices=Release.choices, default=Release.FULL)
    lab_deduct = models.BooleanField(_("take the lab cost off the work first"), default=False)
    referral_pct = models.DecimalField(_("referral (%)"), **PCT,
                                       help_text=_("Optional: for work on another doctor's patient, that doctor gets "
                                                   "this percentage of the basis below, paid by the payer below."))
    referral_payer = models.CharField(_("referral paid by"), max_length=6, choices=Payer.choices, blank=True)
    referral_basis = models.CharField(_("referral counted on"), max_length=4, choices=Basis.choices, blank=True)
    note = models.CharField(_("note"), max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["doctor", "-valid_from"]
        verbose_name = _("doctor agreement")
        verbose_name_plural = _("doctor agreements")
        constraints = [models.UniqueConstraint(fields=["doctor", "valid_from"], condition=models.Q(archived_at=None),
                                               name="one_doctor_agreement_a_day")]

    def __str__(self):
        return f"{self.doctor} {self.valid_from:%d.%m.%Y} {self.get_method_display()}"

    @property
    def own_rate(self):
        return {"salary": Decimal(0), "own_all": Decimal(100), "work": Decimal(100)}.get(self.method, self.own_pct)

    @property
    def other_rate(self):
        """None: work on another doctor's patient is not agreed (flagged, never guessed)."""
        return {"salary": Decimal(0), "work": Decimal(100)}.get(self.method, self.other_pct)

    @property
    def fixed(self):
        return self.fixed_amount if self.method in (self.Method.SALARY, self.Method.FIXED_PERCENT) else None

    def clean(self):
        errors = {}
        if self.method in (self.Method.PERCENT, self.Method.FIXED_PERCENT) and self.own_pct is None:
            errors["own_pct"] = _("Required for this pay method.")
        if self.method in (self.Method.SALARY, self.Method.FIXED_PERCENT):
            if self.fixed_amount is None:
                errors["fixed_amount"] = _("Required for this pay method.")
            if not self.fixed_currency:
                errors["fixed_currency"] = _("Required for this pay method.")
            elif self.fixed_currency == Currency.ALL and self.fixed_amount is not None and self.fixed_amount % 1:
                errors["fixed_amount"] = _("Lek amounts are whole numbers.")
        if self.method == self.Method.WORK and self.fixed_amount is not None:
            errors["fixed_amount"] = _("Only for a wage.")
        terms = [self.referral_pct is not None, bool(self.referral_payer), bool(self.referral_basis)]
        if any(terms) and not all(terms):
            errors["referral_pct"] = _("A referral needs all three: the percentage, who pays it and what it is "
                                       "counted on.")
        last = DayClose.objects.order_by("-day").values_list("day", flat=True).first()
        if self.valid_from and last and self.valid_from <= last:
            errors["valid_from"] = _("%(day)s is closed: new terms start after it.") % {"day": f"{last:%d.%m.%Y}"}
        if errors:
            raise ValidationError(errors)


class CreditUse(models.Model):
    """F1: part of a patient's credit (a deposit, or what was paid above a visit's total) put on a visit, when someone
    presses "Use credit". Not money received: the receipt was counted once, the day the money arrived."""

    person = models.ForeignKey("people.Person", on_delete=models.PROTECT, related_name="credit_uses")
    payment = models.ForeignKey(Payment, on_delete=models.PROTECT, related_name="credit_uses")
    visit = models.ForeignKey("visits.Visit", on_delete=models.PROTECT, related_name="credit_uses")
    amount = models.DecimalField(max_digits=12, decimal_places=2)  # in the payment's currency
    applied_amount = models.DecimalField(max_digits=12, decimal_places=2)  # in the visit's currency
    rate = models.DecimalField(max_digits=14, decimal_places=6, null=True, blank=True)  # visit currency per 1 unit
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.ForeignKey("accounts.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ["created_at", "pk"]

    def __str__(self):
        return f"credit {self.amount} {self.payment.currency} → visit {self.visit_id}"


class DayClose(models.Model):
    """F1: one close per clinic copy and local day. `totals` per currency: opening and counted cash, cash in and out,
    card / transfer / other (reported apart from cash), expected cash and the difference. Never edited afterwards."""

    period_start = models.DateField(null=True, editable=False)
    day = models.DateField(_("day"), unique=True)
    totals = models.JSONField(default=dict)
    # a month close only: each doctor's pay for the calendar month as it was then (finance.agreements.freeze)
    doctor_pay = models.JSONField(default=dict, blank=True, editable=False)
    note = models.CharField(_("reason for a difference"), max_length=300, blank=True)
    closed_at = models.DateTimeField(auto_now_add=True)
    closed_by = models.ForeignKey("accounts.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ["-day"]
        verbose_name = _("day close")
        verbose_name_plural = _("day closes")

    def __str__(self):
        return f"closed {self.day:%d.%m.%Y}"

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValidationError(_("A closed day is never changed."))
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError(_("A closed day is never changed."))
