from django import forms
from django.core.exceptions import ValidationError
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.catalogue.models import Package, Service
from apps.core.money import Currency

from . import services
from .models import QuotationVersion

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


# ---------- One-page builder (A9c) ----------

class BuilderForm(forms.ModelForm):
    """Everything above and below the treatments table."""

    language = forms.ChoiceField(label=_("language"), choices=QuotationVersion.Language.choices)
    currency = forms.ChoiceField(label=_("currency"), choices=Currency.choices)
    option_a = forms.CharField(label=_("Option A"), max_length=120, required=False,
                               widget=forms.TextInput(attrs={"placeholder": _("e.g. Metal-ceramic crowns")}))
    option_b = forms.CharField(label=_("Option B"), max_length=120, required=False,
                               widget=forms.TextInput(attrs={"placeholder": _("e.g. Zirconia crowns")}))
    option_c = forms.CharField(label=_("Option C"), max_length=120, required=False)
    package = forms.ModelChoiceField(label=_("add a package"), queryset=Package.objects.filter(active=True), required=False)

    class Meta:
        model = QuotationVersion
        fields = ["title", "subtitle", "language", "currency", "valid_days", "summary", "show_standard_prices",
                  "discount_type", "discount_value", "previous_quote_amount", "payment_plan", "notes", "internal_note"]
        widgets = {"summary": forms.Textarea(attrs={"rows": 2}), "notes": forms.Textarea(attrs={"rows": 3}),
                   "internal_note": forms.Textarea(attrs={"rows": 2}),
                   "discount_value": forms.NumberInput(attrs=MONEY), "previous_quote_amount": forms.NumberInput(attrs=MONEY)}
        labels = {"notes": _("summary and conditions")}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["payment_plan"].choices = [c for c in QuotationVersion.PaymentPlan.choices if c[0] != "custom"] + (
            [("custom", QuotationVersion.PaymentPlan.CUSTOM.label)] if self.instance.payment_plan == "custom" else [])
        names = list(self.instance.options.values_list("label", flat=True)) if self.instance.pk else []
        for i, key in enumerate(["option_a", "option_b", "option_c"]):
            if i < len(names):
                self.fields[key].initial = names[i]

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("discount_type") == "percent" and (cleaned.get("discount_value") or 0) > 100:
            self.add_error("discount_value", _("A percentage can't be more than 100."))
        if cleaned.get("discount_type") == "none":
            cleaned["discount_value"] = 0
        return cleaned

    def header(self):
        return {f: self.cleaned_data[f] for f in self.Meta.fields}

    def option_names(self):
        return {"A": self.cleaned_data["option_a"], "B": self.cleaned_data["option_b"], "C": self.cleaned_data["option_c"]}


class TreatmentField(forms.ModelChoiceField):
    """The price list, plus "Write your own" (value "own", added to the list by static/js/rows.js)."""

    OWN = "own"

    def to_python(self, value):
        return None if value == self.OWN else super().to_python(value)


class LineRowForm(forms.Form):
    """One treatment row: picked from the price list (name and prices fill in, the name in the preventiv's language),
    or written by hand ("Write your own": a name and a price typed for this patient only)."""

    id = forms.IntegerField(required=False, widget=forms.HiddenInput)
    service = TreatmentField(label=_("treatment"), queryset=Service.objects.none(), required=False)
    name = forms.CharField(label=_("your treatment"), max_length=200, required=False,
                           widget=forms.TextInput(attrs={"class": "own-name", "placeholder": _("e.g. Gum treatment")}))
    teeth = TeethField()
    quantity = forms.IntegerField(label=_("qty"), min_value=1, required=False, widget=forms.NumberInput(attrs={"class": "qty-input", "min": 1}))
    standard_price = forms.DecimalField(label=_("standard price"), min_value=0, decimal_places=2, required=False, widget=forms.NumberInput(attrs={**MONEY, "class": "std-input"}))
    unit_price = forms.DecimalField(label=_("promo price"), min_value=0, decimal_places=2, required=False, widget=forms.NumberInput(attrs={**MONEY, "class": "price-input"}))
    visit_no = forms.IntegerField(label=_("visit"), min_value=1, max_value=9, required=False)
    option = forms.ChoiceField(label=_("option"), required=False, choices=[("", "—"), ("A", "A"), ("B", "B"), ("C", "C")])
    is_included = forms.BooleanField(label=_("included"), required=False)

    def __init__(self, *args, services_qs=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["service"].queryset = services_qs if services_qs is not None else Service.objects.filter(active=True)

    def clean(self):
        cleaned = super().clean()
        if not self.has_changed() or cleaned.get("DELETE"):
            return cleaned
        if not cleaned.get("service") and not (cleaned.get("name") or "").strip():
            raise ValidationError(_("Pick a treatment from the list, or choose “Write your own” and type its name."))
        if not cleaned.get("service") and cleaned.get("unit_price") is None and not cleaned.get("is_included"):
            self.add_error("unit_price", _("Enter the price."))
        return cleaned


class TextRowForm(forms.Form):
    id = forms.IntegerField(required=False, widget=forms.HiddenInput)
    visit_no = forms.IntegerField(required=False, widget=forms.HiddenInput)
    title = forms.CharField(label=_("title"), max_length=120, required=False)
    body = forms.CharField(label=_("text"), required=False, widget=forms.Textarea(attrs={"rows": 3}))


class ExtraRowForm(forms.Form):
    """An extra cost typed freely: travel, hotel, transfer..."""

    id = forms.IntegerField(required=False, widget=forms.HiddenInput)
    name = forms.CharField(label=_("extra cost"), max_length=200, required=False,
                           widget=forms.TextInput(attrs={"placeholder": _("e.g. Travel costs")}))
    amount = forms.DecimalField(label=_("amount"), min_value=0, decimal_places=2, required=False, widget=forms.NumberInput(attrs=MONEY))

    def clean(self):
        cleaned = super().clean()
        if not self.has_changed() or cleaned.get("DELETE"):
            return cleaned
        if not (cleaned.get("name") or "").strip():
            self.add_error("name", _("Type what the cost is for."))
        if cleaned.get("amount") is None:
            self.add_error("amount", _("Enter the amount."))
        return cleaned


LineFormSet = forms.formset_factory(LineRowForm, extra=0, can_delete=True)  # one open row is added by the page
ExtraFormSet = forms.formset_factory(ExtraRowForm, extra=0, can_delete=True)
TextFormSet = forms.formset_factory(TextRowForm, extra=1, can_delete=True)


def line_initial(version):
    return [{
        "id": line.pk, "service": line.service_id, "name": line.name, "teeth": services.format_teeth(line.teeth),
        "quantity": line.quantity, "standard_price": line.standard_price, "unit_price": line.unit_price,
        "visit_no": line.visit_no, "option": services.option_letter(version, line.option), "is_included": line.is_included,
    } for line in version.lines.select_related("option")]


def extra_initial(version):
    return [{"id": e.pk, "name": e.name, "amount": e.amount} for e in version.extras.all()]


def text_initial(version):
    return [{"id": t.pk, "visit_no": t.visit_no, "title": t.title, "body": t.body} for t in version.texts.all()]
