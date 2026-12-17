import uuid
from decimal import Decimal

from django import forms
from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _

from apps.core.images import extension as image_extension
from apps.core.images import compact_photo, validate_image
from apps.core.money import PaymentCurrency
from apps.quotations.forms import MONEY

from .models import ClinicCost, DoctorAgreement, DoctorPayout, Expense, Payment

RECEIPT_MAX_MB = 15
CATEGORY_MODULES = {Expense.Category.FLIGHT: "travel", Expense.Category.HOTEL: "travel",
                    Expense.Category.TRANSFER: "travel", Expense.Category.LEAD: "leads"}


DATE = forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")


def clean_upload(upload):
    """A receipt or bill: a PDF or a photo (made lighter), named from its content, never from the sender's name."""
    if not upload or not hasattr(upload, "content_type"):
        return upload  # unchanged or cleared
    if upload.size > RECEIPT_MAX_MB * 1024 * 1024:
        raise ValidationError(_("The file must be smaller than %(mb)s MB.") % {"mb": RECEIPT_MAX_MB})
    upload.seek(0)
    is_pdf = upload.read(5) == b"%PDF-"
    upload.seek(0)
    if not is_pdf:
        validate_image(upload, RECEIPT_MAX_MB)
        lighter = compact_photo(upload)  # a photographed receipt doesn't need 5 MB
        if lighter is not None:
            return lighter
    upload.name = f"{uuid.uuid4().hex}.{'pdf' if is_pdf else image_extension(upload)}"
    return upload


class CostPaidMixin:
    """L1: "paid" needs the day the money went out (today unless typed, never in the future); "not paid yet" has none."""

    def clean_paid(self, cleaned):
        from django.utils import timezone

        if cleaned.get("status") == Expense.Status.PAID:
            if cleaned.get("paid_on") is None and not (self.instance.pk and self.instance.paid_on is None
                                                       and self._was_paid):
                cleaned["paid_on"] = timezone.localdate()  # an older paid row keeps its own date
            if cleaned.get("paid_on") and cleaned["paid_on"] > timezone.localdate():
                self.add_error("paid_on", _("The day it was paid cannot be in the future."))
        else:
            cleaned["paid_on"] = None
        self.instance.paid_on = cleaned.get("paid_on")

    @property
    def _was_paid(self):
        return type(self.instance).all_objects.filter(pk=self.instance.pk, status=Expense.Status.PAID).exists()


class ExpenseForm(CostPaidMixin, forms.ModelForm):
    # L1 quick entry: these first, everything else under "More"
    QUICK = ("category", "amount", "currency", "paid_by", "status", "method", "paid_on", "bill_patient", "bill_price")
    bill_patient = forms.BooleanField(label=_("Add to the patient's bill"), required=False,
                                      help_text=_("Off: the patient is not charged for this cost."))
    bill_price = forms.DecimalField(label=_("price for the patient"), max_digits=10, decimal_places=2, min_value=0,
                                    required=False, widget=forms.NumberInput(attrs=MONEY))

    class Meta:
        model = Expense
        fields = ["category", "amount", "currency", "paid_by", "status", "method", "paid_on", "date", "description",
                  "supplier", "reference", "doctor", "job_status", "due_date", "visit",
                  "direction", "starts_at", "ends_at", "route", "receipt", "notes"]
        widgets = {
            "date": DATE, "paid_on": DATE, "due_date": DATE,
            "starts_at": forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
            "ends_at": forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
            "amount": forms.NumberInput(attrs=MONEY),
            "notes": forms.Textarea(attrs={"rows": 2}),
            "receipt": forms.ClearableFileInput(attrs={"accept": "image/*,application/pdf"}),
        }

    def __init__(self, *args, person, user=None, **kwargs):
        from apps.clinic.models import Doctor

        super().__init__(*args, **kwargs)
        self.user = user
        self.fields["visit"].queryset = person.visits.all()
        self.fields["visit"].required = False
        self.fields["doctor"].queryset = Doctor.objects.filter(active=True)
        self.fields["date"].label = _("date of the work")
        if self.instance.pk:  # billed once, when the cost is first saved
            del self.fields["bill_patient"], self.fields["bill_price"]
        # P2c: no new travel (flight, hotel, transfer) or advertising rows while that module is off; a saved row keeps its own
        from apps.core import modules

        saved = Expense.all_objects.filter(pk=self.instance.pk).values_list("category", flat=True).first()
        off = {c for c, module in CATEGORY_MODULES.items() if not modules.on(module)} - {saved}
        self.fields["category"].choices = [c for c in self.fields["category"].choices if c[0] not in off]
        self._old_receipt = Expense.all_objects.filter(pk=self.instance.pk).values_list("receipt", flat=True).first() if self.instance.pk else ""

    def clean(self):
        cleaned = super().clean()
        try:
            self.instance.amount, self.instance.currency = cleaned.get("amount"), cleaned.get("currency")
            if cleaned.get("amount") is not None:
                self.instance.freeze_eur()
        except ValidationError as exc:
            self.add_error("currency", exc)
        self.clean_paid(cleaned)
        if cleaned.get("bill_patient"):
            self.bill_error(cleaned)
        billed = self.instance.billed_item_id and Expense.all_objects.get(pk=self.instance.pk).billed_item
        if billed and cleaned.get("visit") != billed.visit:  # L1 review: the cost stays with the visit it is billed on
            self.add_error("visit", _("This cost is on the bill of the visit of %(date)s: it stays with that visit.")
                           % {"date": billed.visit.date.strftime("%d.%m.%Y") if billed.visit.date else "—"})
        return cleaned

    def bill_error(self, cleaned):
        """L1: billing the patient is chosen on purpose, for a cost the clinic paid, on a visit whose price may change.
        services.save_expense checks the visit again under its lock."""
        from .services import bill_refusal

        visit, price = cleaned.get("visit"), cleaned.get("bill_price")
        if visit is None:
            self.add_error("visit", _("Choose the visit whose bill gets this line."))
        elif cleaned.get("paid_by") != Expense.PaidBy.CLINIC:
            self.add_error("bill_patient", _("The patient paid the supplier directly: nothing to add to their bill."))
        elif refusal := bill_refusal(visit, self.user):
            self.add_error("bill_patient", refusal)
        if price is None:
            self.add_error("bill_price", _("Write the price for the patient."))
        elif visit is not None and visit.currency == "ALL" and price != price.to_integral_value():
            self.add_error("bill_price", _("Lek amounts are whole numbers."))

    def clean_receipt(self):
        return clean_upload(self.cleaned_data.get("receipt"))

    def save(self, commit=True):
        expense = super().save(commit=commit)
        if commit and self._old_receipt and self._old_receipt != expense.receipt.name:
            expense.receipt.storage.delete(self._old_receipt)  # replaced or cleared: the old file goes too
        return expense


class TakePaymentForm(forms.Form):
    """F1b: money received at the desk, always dated today and saved only through apps/finance/ledger.py after its
    preview. "At the next visit" saves a reminder that is not money yet."""

    amount = forms.DecimalField(label=_("amount"), max_digits=10, decimal_places=2, min_value=Decimal("0.01"),
                                widget=forms.NumberInput(attrs=MONEY))
    currency = forms.ChoiceField(label=_("currency"), choices=PaymentCurrency.choices)
    method = forms.ChoiceField(label=_("how they paid"), choices=Payment.Method.choices)
    visit = forms.ModelChoiceField(label=_("visit"), queryset=None, required=False)
    rate = forms.DecimalField(label=_("rate (visit currency for 1 unit paid)"), max_digits=14, decimal_places=6,
                              min_value=Decimal("0.000001"), required=False,
                              help_text=_("Only when the visit is in another currency. Typed and confirmed, never guessed."))
    later = forms.BooleanField(label=_("To be paid at the next visit"), required=False)
    note = forms.CharField(label=_("note"), max_length=200, required=False)

    def __init__(self, *args, person, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["visit"].queryset = person.visits.all()


class ExpectedPaymentForm(forms.ModelForm):
    """An amount "to be paid at the next visit": a reminder, not money, so it may still change."""

    class Meta:
        model = Payment
        fields = ["amount", "currency", "visit", "note"]
        widgets = {"amount": forms.NumberInput(attrs=MONEY)}

    def __init__(self, *args, person, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["visit"].queryset = person.visits.all()
        self.fields["visit"].required = False


class ClinicCostForm(CostPaidMixin, forms.ModelForm):
    QUICK = ("kind", "amount", "currency", "status", "method", "paid_on")

    class Meta:
        model = ClinicCost
        fields = ["kind", "amount", "currency", "status", "method", "paid_on", "date", "description", "supplier",
                  "reference", "due_date", "document"]
        widgets = {"date": DATE, "paid_on": DATE, "due_date": DATE, "amount": forms.NumberInput(attrs=MONEY),
                   "kind": forms.TextInput(attrs={"list": "cost-kinds", "autocomplete": "off"}),
                   "document": forms.ClearableFileInput(attrs={"accept": "image/*,application/pdf"})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["date"].label = _("date of the work")
        self.fields["description"].label = _("note")
        self.fields["status"].required = False  # older pages and scripts send no status: a clinic cost is paid

    def clean_status(self):
        return self.cleaned_data.get("status") or Expense.Status.PAID

    def clean_document(self):
        return clean_upload(self.cleaned_data.get("document"))

    def clean(self):
        cleaned = super().clean()
        try:
            self.instance.amount, self.instance.currency = cleaned.get("amount"), cleaned.get("currency")
            if cleaned.get("amount") is not None:
                self.instance.freeze_eur()
        except ValidationError as exc:
            self.add_error("currency", exc)
        self.clean_paid(cleaned)
        return cleaned


class DoctorPayoutForm(forms.ModelForm):
    class Meta:
        model = DoctorPayout
        fields = ["date", "to_doctor", "from_doctor", "amount", "currency", "note"]
        widgets = {"date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"), "amount": forms.NumberInput(attrs=MONEY)}

    def __init__(self, *args, **kwargs):
        from apps.clinic.models import Doctor

        super().__init__(*args, **kwargs)
        self.fields["to_doctor"].queryset = self.fields["from_doctor"].queryset = Doctor.objects.filter(active=True)
        self.fields["from_doctor"].empty_label = _("The clinic")

    def clean_from_doctor(self):
        """F3b: only a confirmed report pays one doctor from another (My money); this form records the clinic's."""
        if self.cleaned_data.get("from_doctor"):
            raise forms.ValidationError(_("A payment between doctors is reported by the doctor who paid and confirmed "
                                          "by the one who received it or the Owner, on My money."))
        return None


class PayMethodsForm(forms.Form):
    """F2b: the doctor pay methods the clinic uses (Owner). None ticked = doctor agreements off. Only the owner's two
    rules of 2026-12-16 are offered: the older percentage methods stay off."""

    methods = forms.MultipleChoiceField(
        label=_("Pay methods the clinic uses"), required=False, widget=forms.CheckboxSelectMultiple,
        choices=[c for c in DoctorAgreement.Method.choices if c[0] in ("work", "salary")])


class DoctorAgreementForm(forms.ModelForm):
    """F2b: one doctor's terms from a date. Only the methods the clinic turned on can be picked."""

    class Meta:
        model = DoctorAgreement
        fields = ["doctor", "valid_from", "method", "fixed_amount", "fixed_currency", "release", "note"]
        widgets = {"valid_from": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
                   "fixed_amount": forms.NumberInput(attrs=MONEY)}
        labels = {"fixed_amount": _("Wage per month"), "fixed_currency": _("Currency of the wage")}
        help_texts = {"release": _("Own work only: when the doctor's part of a payment counts.")}

    def __init__(self, *args, methods=(), **kwargs):
        from apps.clinic.models import Doctor

        super().__init__(*args, **kwargs)
        self.fields["doctor"].queryset = Doctor.objects.filter(active=True)
        self.fields["method"].choices = [c for c in DoctorAgreement.Method.choices if c[0] in methods]
