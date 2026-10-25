from django import forms
from django.core.exceptions import ValidationError
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.catalogue.models import Package, Service, TextBlock
from apps.core.money import Currency

from . import services
from .models import QuotationLine, QuotationVersion

MONEY = {"step": "0.01", "min": "0", "inputmode": "decimal"}


class TeethField(forms.CharField):
    """Free text like '14-24, 36' turned into a list of tooth numbers."""

    def __init__(self, **kwargs):
        kwargs.setdefault("required", False)
        kwargs.setdefault("label", _("teeth"))
        kwargs.setdefault("widget", forms.TextInput(attrs={"placeholder": "14-24, 36", "class": "teeth-input"}))
        super().__init__(**kwargs)

    def clean(self, value):
        return services.parse_teeth(super().clean(value))


class OptionChoiceMixin:
    def limit_options(self, version):
        self.fields["option"].queryset = version.options.all()
        self.fields["option"].empty_label = _("All options") if version.options.exists() else "—"
        if not version.options.exists():
            self.fields["option"].widget = forms.HiddenInput()


class HeaderForm(forms.ModelForm):
    language = forms.ChoiceField(label=_("language"), choices=QuotationVersion.Language.choices)
    currency = forms.ChoiceField(label=_("currency"), choices=Currency.choices)

    class Meta:
        model = QuotationVersion
        fields = ["title", "subtitle", "language", "currency", "valid_days", "summary", "notes", "internal_note"]
        widgets = {"summary": forms.Textarea(attrs={"rows": 2}), "notes": forms.Textarea(attrs={"rows": 2}),
                   "internal_note": forms.Textarea(attrs={"rows": 2})}

    def save(self, commit=True):
        version = self.instance
        language, currency = self.cleaned_data["language"], self.cleaned_data["currency"]
        stored = QuotationVersion.objects.get(pk=version.pk)
        version.language, version.currency = stored.language, stored.currency  # changed through services below
        version.save()
        services.change_language(version, language)
        services.change_currency(version, currency)
        return version


class PricingForm(forms.ModelForm):
    class Meta:
        model = QuotationVersion
        fields = ["discount_type", "discount_value", "previous_quote_amount", "show_standard_prices"]
        widgets = {"discount_value": forms.NumberInput(attrs=MONEY), "previous_quote_amount": forms.NumberInput(attrs=MONEY)}

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("discount_type") == "percent" and (cleaned.get("discount_value") or 0) > 100:
            self.add_error("discount_value", _("A percentage can't be more than 100."))
        if cleaned.get("discount_type") == "none":
            cleaned["discount_value"] = 0
        return cleaned


class PaymentForm(forms.ModelForm):
    ROWS = 6

    class Meta:
        model = QuotationVersion
        fields = ["payment_plan"]
        widgets = {"payment_plan": forms.RadioSelect}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        rows = list(self.instance.installments or [])
        for i in range(self.ROWS):
            row = rows[i] if i < len(rows) else {}
            self.fields[f"label_{i}"] = forms.CharField(required=False, max_length=80, initial=row.get("label", ""),
                                                        widget=forms.TextInput(attrs={"placeholder": _("e.g. Deposit")}))
            self.fields[f"amount_{i}"] = forms.DecimalField(required=False, min_value=0, decimal_places=2, initial=row.get("amount"),
                                                            widget=forms.NumberInput(attrs=MONEY))

    def rows(self):
        return [(self[f"label_{i}"], self[f"amount_{i}"]) for i in range(self.ROWS)]

    def save(self, commit=True):
        version = super().save(commit=False)
        version.installments = [
            {"label": self.cleaned_data[f"label_{i}"], "amount": str(self.cleaned_data[f"amount_{i}"])}
            for i in range(self.ROWS) if self.cleaned_data.get(f"amount_{i}") is not None
        ]
        version.save()
        return version


class LineForm(OptionChoiceMixin, forms.ModelForm):
    teeth_text = TeethField()

    class Meta:
        model = QuotationLine
        fields = ["name", "description", "teeth_text", "quantity", "unit_price", "standard_price", "is_included", "visit_no", "option"]
        widgets = {"unit_price": forms.NumberInput(attrs=MONEY), "standard_price": forms.NumberInput(attrs=MONEY),
                   "quantity": forms.NumberInput(attrs={"min": 1, "class": "qty-input"}),
                   "visit_no": forms.NumberInput(attrs={"min": 1, "max": 9})}

    def __init__(self, *args, version, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["teeth_text"].initial = services.format_teeth(self.instance.teeth)
        self.limit_options(version)


class AddServiceForm(OptionChoiceMixin, forms.Form):
    service = forms.ModelChoiceField(label=_("treatment from the price list"), queryset=Service.objects.none())
    quantity = forms.IntegerField(label=_("quantity"), min_value=1, initial=1, widget=forms.NumberInput(attrs={"class": "qty-input"}))
    teeth_text = TeethField()
    visit_no = forms.IntegerField(label=_("visit"), min_value=1, max_value=9, required=False)
    option = forms.ModelChoiceField(label=_("option"), queryset=None, required=False)

    def __init__(self, *args, version, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["service"].queryset = Service.objects.filter(active=True).select_related("category")
        self.fields["service"].label_from_instance = lambda s: f"{s.tr('name', version.language)} · {'INCLUDED' if s.included else s.price}"
        self.limit_options(version)


class AddCustomForm(OptionChoiceMixin, forms.Form):
    name = forms.CharField(label=_("treatment not in the price list"), max_length=200)
    unit_price = forms.DecimalField(label=_("price"), min_value=0, decimal_places=2, widget=forms.NumberInput(attrs=MONEY))
    quantity = forms.IntegerField(label=_("quantity"), min_value=1, initial=1)
    visit_no = forms.IntegerField(label=_("visit"), min_value=1, max_value=9, required=False)
    option = forms.ModelChoiceField(label=_("option"), queryset=None, required=False)
    save_to_list = forms.BooleanField(label=_("also save to the price list"), required=False)

    def __init__(self, *args, version, **kwargs):
        super().__init__(*args, **kwargs)
        self.limit_options(version)


class AddPackageForm(OptionChoiceMixin, forms.Form):
    package = forms.ModelChoiceField(label=_("package"), queryset=Package.objects.filter(active=True))
    option = forms.ModelChoiceField(label=_("option"), queryset=None, required=False)

    def __init__(self, *args, version, **kwargs):
        super().__init__(*args, **kwargs)
        self.limit_options(version)


class OptionForm(forms.Form):
    label = forms.CharField(label=_("option name"), max_length=120, widget=forms.TextInput(attrs={"placeholder": _("e.g. Option B – zirconia")}))


class TextForm(forms.Form):
    title = forms.CharField(label=_("title"), max_length=120)
    body = forms.CharField(label=_("text"), widget=forms.Textarea(attrs={"rows": 3}))


class AddTextForm(forms.Form):
    block = forms.ModelChoiceField(label=_("add a text from the library"), queryset=TextBlock.objects.filter(active=True))


class AcceptForm(forms.Form):
    accepted_on = forms.DateField(label=_("accepted on"), initial=timezone.localdate, widget=forms.DateInput(attrs={"type": "date"}))
    option = forms.ModelChoiceField(label=_("option chosen"), queryset=None, required=False)
    note = forms.CharField(label=_("how did they confirm?"), max_length=250, required=False,
                           widget=forms.TextInput(attrs={"placeholder": _("e.g. Confirmed by phone")}))

    def __init__(self, *args, version, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["option"].queryset = version.options.all()
        if not version.options.exists():
            self.fields.pop("option")
        else:
            self.fields["option"].required = True


class DeclineForm(forms.Form):
    note = forms.CharField(label=_("reason (optional)"), max_length=250, required=False)


def errors_text(exc):
    if isinstance(exc, ValidationError):
        return " ".join(exc.messages)
    return str(exc)
