from django import forms
from django.utils.translation import gettext_lazy as _

from .models import Package, PackageLine, Service, ServiceCategory, TextBlock

MONEY = {"step": "0.01", "min": "0", "inputmode": "decimal"}


class ServiceRowForm(forms.ModelForm):
    """The one-row editor on the price list."""

    class Meta:
        model = Service
        fields = ["category", "name_en", "name_it", "name_sq", "price", "standard_price", "price_lek", "unit", "included", "active"]
        widgets = {
            "price": forms.NumberInput(attrs=MONEY),
            "standard_price": forms.NumberInput(attrs=MONEY),
            "price_lek": forms.NumberInput(attrs={"step": "100", "min": "0", "inputmode": "numeric"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # One name is enough: the clinic often writes only the Italian one; the other is copied from it.
        self.fields["name_en"].required = False

    def clean(self):
        cleaned = super().clean()
        en, it = (cleaned.get("name_en") or "").strip(), (cleaned.get("name_it") or "").strip()
        if not en and not it:
            self.add_error("name_en", _("Write the name in English or Italian."))
        elif not en:
            cleaned["name_en"] = it
        std, price = cleaned.get("standard_price"), cleaned.get("price")
        if std is not None and price is not None and std < price:
            self.add_error("standard_price", _("The standard price should not be lower than the price."))
        return cleaned


class ServiceForm(ServiceRowForm):
    """Full editor with descriptions, warranty and notes."""

    class Meta(ServiceRowForm.Meta):
        fields = [
            "category", "name_en", "name_it", "name_sq", "description_en", "description_it", "unit", "price", "standard_price",
            "price_lek", "currency", "included", "price_list_note", "warranty_en", "warranty_it", "active", "notes", "order",
        ]
        widgets = {
            **ServiceRowForm.Meta.widgets,
            "description_en": forms.Textarea(attrs={"rows": 2}),
            "description_it": forms.Textarea(attrs={"rows": 2}),
        }


class CategoryForm(forms.ModelForm):
    class Meta:
        model = ServiceCategory
        fields = ["name_en", "name_it", "order"]


class PackageForm(forms.ModelForm):
    class Meta:
        model = Package
        fields = ["name", "description", "active"]


class PackageLineForm(forms.ModelForm):
    class Meta:
        model = PackageLine
        fields = ["service", "quantity", "visit_no"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["service"].queryset = Service.objects.filter(active=True).select_related("category")


PackageLineFormSet = forms.inlineformset_factory(
    Package, PackageLine, form=PackageLineForm, extra=3, can_delete=True, min_num=1, validate_min=True,
)


class TextBlockForm(forms.ModelForm):
    class Meta:
        model = TextBlock
        fields = ["kind", "title_en", "title_it", "title_sq", "body_en", "body_it", "body_sq", "visit_no", "default_on", "suggest_above", "active", "order"]
        widgets = {"body_en": forms.Textarea(attrs={"rows": 5}), "body_it": forms.Textarea(attrs={"rows": 5}),
                   "body_sq": forms.Textarea(attrs={"rows": 5}),
                   "suggest_above": forms.NumberInput(attrs=MONEY)}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["body_en"].required = False  # a consent form may be written in Albanian only

    def clean(self):
        data = super().clean()
        if not (data.get("body_en") or data.get("body_it") or data.get("body_sq")):
            self.add_error("body_en", _("Write the text in at least one language."))
        elif data.get("kind") != TextBlock.Kind.CONSENT and not data.get("body_en"):
            self.add_error("body_en", _("Preventiv texts need the English text."))
        return data
