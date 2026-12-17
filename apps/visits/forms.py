from django import forms
from django.core.exceptions import ValidationError
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from apps.catalogue.models import Service
from apps.quotations.forms import MONEY, TeethField

from .models import Appointment, Visit


class PreventivChoice(forms.ModelChoiceField):
    def label_from_instance(self, version):
        from apps.quotations.totals import compute

        options = compute(version)["options"]
        total = options[0]["total"] if options else 0
        symbol = "€" if version.currency == "EUR" else "ALL "
        return f"{version.display_ref} · {version.get_status_display()} · {symbol}{total:,.2f}".replace(",", " ")


class VisitForm(forms.ModelForm):
    quotation_version = PreventivChoice(label=_("preventiv"), queryset=None, required=False,
                                        help_text=_("Visit 1 is paid the first half of its promotional price, visit 2 the second half."))

    class Meta:
        model = Visit
        fields = ["number", "status", "date", "end_date", "doctor", "quotation_version", "currency", "discount", "notes",
                  "internal_note"]

    def __init__(self, *args, person=None, legacy=False, **kwargs):
        from apps.clinic.models import Doctor
        from apps.quotations.models import QuotationVersion

        super().__init__(*args, **kwargs)
        doctors = Doctor.objects.filter(Q(active=True) | Q(pk=self.instance.doctor_id))
        if doctors.exists():
            self.fields["doctor"].queryset = doctors
        else:  # a clinic without a doctor list: no box
            del self.fields["doctor"]
        self.legacy = legacy  # a visit made before 2026-10-26, with its own treatment rows
        versions = QuotationVersion.objects.filter(quotation__person=person, quotation__archived_at__isnull=True,
                                                   status__in=["sent", "accepted"]).select_related("quotation").order_by("-created_at")
        from apps.core import modules

        self.quotes_on = modules.on("preventiva")
        if not self.quotes_on:  # no new link while Quotations is off; the visit keeps the preventiv it has
            versions = versions.none()
        current = self.instance.quotation_version_id
        self.fields["quotation_version"].queryset = versions | QuotationVersion.objects.filter(pk=current) if current else versions
        self.fields["quotation_version"].required = bool(not legacy and (self.quotes_on or current))
        self.fields["quotation_version"].empty_label = _("Choose the preventiv…")
        if not self.instance.pk and not current:  # a new visit: the newest accepted preventiv, else the newest sent one
            best = versions.filter(status="accepted").first() or versions.first()
            if best:
                self.initial["quotation_version"] = best.pk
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
        if not self.legacy and (self.quotes_on or cleaned.get("quotation_version")) and cleaned.get("number") not in (None, 1, 2):
            self.add_error("number", _("A visit linked to a preventiv is visit 1 (first half) or visit 2 (second half)."))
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
    doctor = forms.ModelChoiceField(label=_("done by"), queryset=None, required=False,
                                    empty_label=_("The visit's doctor"))

    def __init__(self, *args, services_qs=None, doctors_qs=None, **kwargs):
        from apps.clinic.models import Doctor

        super().__init__(*args, **kwargs)
        self.fields["service"].queryset = services_qs if services_qs is not None else Service.objects.filter(active=True)
        self.fields["doctor"].queryset = doctors_qs if doctors_qs is not None else Doctor.objects.filter(active=True)
        if self.fields["doctor"].queryset.count() < 2:  # one doctor: no box, and what Klinika saved stays
            del self.fields["doctor"]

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
             "unit_price": i.unit_price, "is_included": i.is_included, "doctor": i.doctor_id} for i in visit.items.all()]


def row_data(formset):
    """The rows that were filled in or already existed, ready for services.save_visit."""
    rows = []
    for form in formset.forms:
        c = form.cleaned_data
        if not c or (not form.has_changed() and not c.get("id")):
            continue
        rows.append({**c, "delete": c.get("DELETE", False)})
    return rows



def _chairs(form):
    """K1b: the chair box only when the clinic has chairs (Settings → Chairs); a switched-off one stays on its rows."""
    from apps.clinic.models import Chair

    current = form.instance.chair_id if form.instance.pk else None
    form.fields["chair"].queryset = Chair.objects.filter(Q(active=True) | Q(pk=current))
    if not form.fields["chair"].queryset.exists():
        del form.fields["chair"]


class AppointmentForm(forms.ModelForm):
    class Meta:
        model = Appointment
        fields = ["starts_at", "duration_minutes", "chair", "what", "status", "notes"]
        widgets = {"starts_at": forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
                   "duration_minutes": forms.NumberInput(attrs={"min": 5, "step": 5})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _chairs(self)


class BookForm(forms.ModelForm):
    """Calendar → "+": an appointment for a patient in one step (a new visit under the doctor)."""

    doctor = forms.ModelChoiceField(label=_("doctor"), queryset=None, required=False)

    class Meta:
        model = Appointment
        fields = ["starts_at", "duration_minutes", "chair", "what", "notes"]
        widgets = AppointmentForm.Meta.widgets

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        from apps.clinic.models import Doctor

        self.fields["doctor"].queryset = Doctor.objects.filter(active=True)
        self.fields["doctor"].required = self.fields["doctor"].queryset.exists()
        _chairs(self)
        self.order_fields(["doctor", "starts_at", "duration_minutes", "chair", "what", "notes"])
