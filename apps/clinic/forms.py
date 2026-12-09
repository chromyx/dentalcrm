from decimal import Decimal, InvalidOperation

from django import forms
from django.core.exceptions import ValidationError
from django.utils import timezone
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from apps.catalogue.models import Service
from apps.core.money import Currency
from apps.finance.models import Payment
from apps.people.services import normalize_phone
from apps.quotations.services import parse_teeth

from .models import Doctor, Receipt

PHOTO_FOLDERS = [("xray", gettext_lazy("X-ray")), ("before", gettext_lazy("Photo before")),
                 ("after", gettext_lazy("Photo after"))]
METHODS = [m for m in Payment.Method.choices if m[0] != Payment.Method.FINANCING]


class RegisterForm(forms.Form):
    first_name = forms.CharField(label=gettext_lazy("first name"), max_length=80, required=False)
    last_name = forms.CharField(label=gettext_lazy("last name"), max_length=80, required=False)
    phone = forms.CharField(label=gettext_lazy("phone"), max_length=30, required=False)
    doctor = forms.ModelChoiceField(label=gettext_lazy("doctor"), queryset=Doctor.objects.filter(active=True),
                                    required=False, empty_label="—")
    date = forms.DateField(label=gettext_lazy("date"), initial=timezone.localdate,
                           widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"))
    currency = forms.ChoiceField(label=gettext_lazy("currency"), choices=Currency.choices, initial=Currency.ALL)
    paid = forms.DecimalField(label=gettext_lazy("paid now"), min_value=0, max_digits=10, decimal_places=2, required=False)
    method = forms.ChoiceField(label=gettext_lazy("how they paid"), choices=METHODS, initial=Payment.Method.CASH)
    photo_folder = forms.ChoiceField(label=gettext_lazy("photos are"), choices=PHOTO_FOLDERS, initial="xray")
    note = forms.CharField(label=gettext_lazy("note (never printed)"), required=False,
                           widget=forms.Textarea(attrs={"rows": 2}))

    def __init__(self, *args, person=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.person = person
        if person is not None:  # an existing patient: name and phone are already in the file
            for name in ("first_name", "last_name", "phone"):
                self.fields.pop(name)
        else:
            self.fields["first_name"].widget.attrs["autofocus"] = True

    def clean_phone(self):
        return normalize_phone(self.cleaned_data["phone"], region="AL")  # local patients: 069… is Albanian; +39… still works

    def clean(self):
        data = super().clean()
        if self.person is None and not (data.get("first_name") or data.get("last_name")):
            self.add_error("first_name", _("Write the patient's name."))
        return data


def treatment_rows(post):
    """The treatment rows typed on the page: [{"service", "name", "teeth", "unit_price"}], and the errors found."""
    services = {str(s.pk): s for s in Service.objects.filter(active=True)}
    rows, errors = [], []
    for n, (service_id, name, teeth, price) in enumerate(zip(post.getlist("row_service"), post.getlist("row_name"),
                                                            post.getlist("row_teeth"), post.getlist("row_price")), 1):
        name, price = name.strip(), price.strip().replace(" ", "")
        service = services.get(service_id)
        if not (name or service or price):
            continue  # an empty row is simply left out
        if not name and not service:
            errors.append(_("Row %(n)s: write the treatment.") % {"n": n})
            continue
        try:
            row_teeth = parse_teeth(teeth)
        except ValidationError as exc:
            errors.append(_("Row %(n)s: %(error)s") % {"n": n, "error": " ".join(exc.messages)})
            continue
        if price:
            try:
                price = Decimal(price.replace(",", "."))
            except InvalidOperation:
                price = Decimal("-1")
            if price < 0:
                errors.append(_("Row %(n)s: the price must be a number.") % {"n": n})
                continue
        elif not service:
            errors.append(_("Row %(n)s: write the price.") % {"n": n})
            continue
        rows.append({"service": service, "name": name, "teeth": row_teeth, "unit_price": price if price != "" else None})
    return rows, errors


class ReceiptForm(forms.ModelForm):
    class Meta:
        model = Receipt
        fields = ["nivf", "public"]
