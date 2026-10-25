from django import forms
from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _

from apps.catalogue.models import Service
from apps.quotations.forms import MONEY, TeethField

from .models import Appointment, Visit


class VisitForm(forms.ModelForm):
    class Meta:
        model = Visit
        fields = ["number", "status", "date", "end_date", "currency", "discount", "notes", "internal_note"]
        widgets = {
            "date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "end_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "number": forms.NumberInput(attrs={"min": 1, "class": "qty-input"}),
            "discount": forms.NumberInput(attrs=MONEY),
            "notes": forms.Textarea(attrs={"rows": 2}),
            "internal_note": forms.Textarea(attrs={"rows": 2}),
        }

    def clean(self):
        cleaned = super().clean()
        status, date, end = cleaned.get("status"), cleaned.get("date"), cleaned.get("end_date")
        if status in (Visit.Status.BOOKED, Visit.Status.DONE) and not date:
            self.add_error("date", _("A booked or done visit needs a date."))
        if end and date and end < date:
            self.add_error("end_date", _("The end can't be before the start."))
        if end and not date:
            self.add_error("date", _("Enter the start date too."))
        return cleaned


class ItemRowForm(forms.Form):
    """One treatment row, picked from the price list (this patient's price fills in)."""

    id = forms.IntegerField(required=False, widget=forms.HiddenInput)
    service = forms.ModelChoiceField(label=_("treatment"), queryset=Service.objects.none(), required=False)
    name = forms.CharField(max_length=200, required=False, widget=forms.HiddenInput)
    teeth = TeethField()
    quantity = forms.IntegerField(label=_("qty"), min_value=1, required=False, widget=forms.NumberInput(attrs={"class": "qty-input", "min": 1}))
    unit_price = forms.DecimalField(label=_("price"), min_value=0, decimal_places=2, required=False, widget=forms.NumberInput(attrs={**MONEY, "class": "price-input"}))
    is_included = forms.BooleanField(label=_("included"), required=False)

    def __init__(self, *args, services_qs=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["service"].queryset = services_qs if services_qs is not None else Service.objects.filter(active=True)

    def clean(self):
        cleaned = super().clean()
        if not self.has_changed() or cleaned.get("DELETE"):
            return cleaned
        if not cleaned.get("service") and not cleaned.get("id"):
            raise ValidationError(_("Pick a treatment from the price list. New treatments are added in the price list."))
        if not cleaned.get("service") and not (cleaned.get("name") or "").strip():
            raise ValidationError(_("Pick a treatment from the price list."))
        if not cleaned.get("service") and cleaned.get("unit_price") is None and not cleaned.get("is_included"):
            self.add_error("unit_price", _("Enter the price."))
        return cleaned


ItemFormSet = forms.formset_factory(ItemRowForm, extra=0, can_delete=True)  # rows are added with “+ Add treatment”


def item_initial(visit):
    from apps.quotations.services import format_teeth

    if visit.pk is None:
        return []
    return [{"id": i.pk, "service": i.service_id, "name": i.name, "teeth": format_teeth(i.teeth), "quantity": i.quantity,
             "unit_price": i.unit_price, "is_included": i.is_included} for i in visit.items.all()]


def row_data(formset):
    """The rows that were filled in or already existed, ready for services.save_visit."""
    rows = []
    for form in formset.forms:
        c = form.cleaned_data
        if not c or (not form.has_changed() and not c.get("id")):
            continue
        rows.append({**c, "delete": c.get("DELETE", False)})
    return rows



class AppointmentForm(forms.ModelForm):
    class Meta:
        model = Appointment
        fields = ["starts_at", "duration_minutes", "what", "status", "notes"]
        widgets = {"starts_at": forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
                   "duration_minutes": forms.NumberInput(attrs={"min": 5, "step": 5})}
