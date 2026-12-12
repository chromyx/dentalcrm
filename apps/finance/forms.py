import uuid

from django import forms
from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _

from apps.core.images import extension as image_extension
from apps.core.images import compact_photo, validate_image
from apps.quotations.forms import MONEY

from .models import ClinicCost, DoctorPayout, Expense, Payment

RECEIPT_MAX_MB = 15
CATEGORY_MODULES = {Expense.Category.FLIGHT: "travel", Expense.Category.HOTEL: "travel",
                    Expense.Category.TRANSFER: "travel", Expense.Category.LEAD: "leads"}


class ExpenseForm(forms.ModelForm):
    class Meta:
        model = Expense
        fields = ["category", "description", "amount", "currency", "date", "status", "paid_by", "supplier", "visit",
                  "direction", "starts_at", "ends_at", "route", "reference", "receipt", "notes"]
        widgets = {
            "date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "starts_at": forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
            "ends_at": forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
            "amount": forms.NumberInput(attrs=MONEY),
            "notes": forms.Textarea(attrs={"rows": 2}),
            "receipt": forms.ClearableFileInput(attrs={"accept": "image/*,application/pdf"}),
        }

    def __init__(self, *args, person, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["visit"].queryset = person.visits.all()
        self.fields["visit"].required = False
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
        return cleaned

    def clean_receipt(self):
        upload = self.cleaned_data.get("receipt")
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
        upload.name = f"{uuid.uuid4().hex}.{'pdf' if is_pdf else image_extension(upload)}"  # from the content, not the name
        return upload

    def save(self, commit=True):
        expense = super().save(commit=commit)
        if commit and self._old_receipt and self._old_receipt != expense.receipt.name:
            expense.receipt.storage.delete(self._old_receipt)  # replaced or cleared: the old file goes too
        return expense


class PaymentForm(forms.ModelForm):
    class Meta:
        model = Payment
        fields = ["kind", "status", "amount", "currency", "date", "method", "visit", "note"]
        widgets = {"date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"), "amount": forms.NumberInput(attrs=MONEY)}

    def __init__(self, *args, person, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["visit"].queryset = person.visits.all()
        self.fields["visit"].required = False
        self.fields["status"].required = False  # paid unless "to be paid at the next visit" is chosen

    def clean_status(self):
        return self.cleaned_data.get("status") or Payment.Status.PAID

    def clean(self):
        cleaned = super().clean()
        try:
            self.instance.amount, self.instance.currency = cleaned.get("amount"), cleaned.get("currency")
            if cleaned.get("amount") is not None:
                self.instance.freeze_eur()
        except ValidationError as exc:
            self.add_error("currency", exc)
        return cleaned


class ClinicCostForm(forms.ModelForm):
    class Meta:
        model = ClinicCost
        fields = ["date", "kind", "description", "amount", "currency"]
        widgets = {"date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"), "amount": forms.NumberInput(attrs=MONEY),
                   "kind": forms.TextInput(attrs={"list": "cost-kinds", "autocomplete": "off"})}

    def clean(self):
        cleaned = super().clean()
        try:
            self.instance.amount, self.instance.currency = cleaned.get("amount"), cleaned.get("currency")
            if cleaned.get("amount") is not None:
                self.instance.freeze_eur()
        except ValidationError as exc:
            self.add_error("currency", exc)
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
