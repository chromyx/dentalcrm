import uuid

from django import forms
from django.utils.translation import gettext_lazy as _
from PIL import Image

from .images import EXTENSIONS
from .models import ClinicSettings, ExchangeRate

LOGO_MAX_BYTES = 2 * 1024 * 1024
LOGO_FORMATS = {"PNG", "JPEG", "WEBP"}


class ClinicDetailsForm(forms.ModelForm):
    # A website typed without "https://" gets it added.
    website = forms.URLField(label=_("website"), required=False, assume_scheme="https")
    google_maps_url = forms.URLField(label=_("Google Maps link"), required=False, assume_scheme="https", max_length=500,
                                     help_text=_("The clinic on Google Maps: reviews and location. Printed as a link at the end of every preventiv."))

    class Meta:
        model = ClinicSettings
        fields = ["name", "legal_name", "tax_id", "address", "phone", "email", "website", "google_maps_url",
                  "international_part", "display_currency"]
        widgets = {"address": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["display_currency"].required = False  # F1a: not sent = keep the current one

    def clean_display_currency(self):
        return self.cleaned_data.get("display_currency") or self.instance.display_currency or "EUR"


class PreventivDefaultsForm(forms.ModelForm):
    class Meta:
        model = ClinicSettings
        fields = [
            "default_phone_region", "lead_stale_days", "default_currency", "quote_validity_days", "quote_reference_prefix", "followup_after_quote_days", "included_services_threshold",
            "pdf_header_color", "pdf_section_color", "pdf_total_color", "pdf_show_cents",
        ]
        widgets = {
            "pdf_header_color": forms.TextInput(attrs={"type": "color"}),
            "pdf_section_color": forms.TextInput(attrs={"type": "color"}),
            "pdf_total_color": forms.TextInput(attrs={"type": "color"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        from .modules import on

        if not self.instance.international_part or not on("leads"):
            del self.fields["lead_stale_days"]  # leads are part of the international side (3.2)

    def clean_default_phone_region(self):
        import phonenumbers

        region = self.cleaned_data["default_phone_region"].strip().upper()
        if region not in phonenumbers.SUPPORTED_REGIONS:
            raise forms.ValidationError(_("Use a two-letter country code such as IT or AL."))
        return region

    def clean_quote_reference_prefix(self):
        prefix = self.cleaned_data["quote_reference_prefix"].strip().upper()
        if not prefix.isalnum():
            raise forms.ValidationError(_("Use letters and numbers only."))
        return prefix


WARRANTY_MAX_BYTES = 10 * 1024 * 1024


class WarrantyForm(forms.ModelForm):
    class Meta:
        model = ClinicSettings
        fields = ["warranty_pdf"]
        widgets = {"warranty_pdf": forms.FileInput(attrs={"accept": "application/pdf"})}
        help_texts = {"warranty_pdf": ""}  # the card above already says what it is for

    def clean_warranty_pdf(self):
        from pypdf import PdfReader

        pdf = self.cleaned_data.get("warranty_pdf")
        if not pdf:
            raise forms.ValidationError(_("Choose a PDF file."))
        if pdf.size > WARRANTY_MAX_BYTES:
            raise forms.ValidationError(_("The PDF must be smaller than 10 MB."))
        try:
            pdf.seek(0)
            reader = PdfReader(pdf)
            if reader.is_encrypted or not reader.pages:
                raise ValueError("encrypted or empty")
        except Exception as exc:
            raise forms.ValidationError(_("This file is not a readable PDF (or it is password protected).")) from exc
        pdf.seek(0)
        pdf.name = f"warranty-{uuid.uuid4().hex[:12]}.pdf"  # never the uploaded name
        return pdf


class LogoForm(forms.ModelForm):
    class Meta:
        model = ClinicSettings
        fields = ["logo"]
        widgets = {"logo": forms.FileInput(attrs={"accept": "image/png,image/jpeg,image/webp"})}

    def clean_logo(self):
        logo = self.cleaned_data.get("logo")
        if not logo:
            raise forms.ValidationError(_("Choose an image file."))
        if logo.size > LOGO_MAX_BYTES:
            raise forms.ValidationError(_("The logo must be smaller than 2 MB."))
        try:
            logo.seek(0)
            with Image.open(logo) as img:
                fmt = img.format
                img.verify()
        except Exception as exc:
            raise forms.ValidationError(_("This file is not a readable image.")) from exc
        if fmt not in LOGO_FORMATS:
            raise forms.ValidationError(_("Use a PNG, JPEG or WEBP image."))
        logo.seek(0)
        logo.name = f"{uuid.uuid4().hex}.{EXTENSIONS[fmt]}"  # named by its content, never by the uploaded name
        return logo


class AppIconForm(forms.ModelForm):
    """Any square-ish picture becomes the app icon: cut to a square from the centre and stored as a 512 px PNG."""

    class Meta:
        model = ClinicSettings
        fields = ["app_icon"]
        widgets = {"app_icon": forms.FileInput(attrs={"accept": "image/png,image/jpeg,image/webp"})}

    def clean_app_icon(self):
        upload = self.cleaned_data.get("app_icon")
        if not upload:
            raise forms.ValidationError(_("Choose an image file."))
        if upload.size > LOGO_MAX_BYTES:
            raise forms.ValidationError(_("The image must be smaller than 2 MB."))
        try:
            upload.seek(0)
            with Image.open(upload) as img:
                fmt = img.format
                img.load()
                side = min(img.size)
                left, top = (img.width - side) // 2, (img.height - side) // 2
                square = img.convert("RGBA").crop((left, top, left + side, top + side)).resize((512, 512), Image.LANCZOS)
        except Exception as exc:
            raise forms.ValidationError(_("This file is not a readable image.")) from exc
        if fmt not in LOGO_FORMATS:
            raise forms.ValidationError(_("Use a PNG, JPEG or WEBP image."))
        import io
        import uuid

        from django.core.files.base import ContentFile

        buf = io.BytesIO()
        square.save(buf, "PNG", optimize=True)
        return ContentFile(buf.getvalue(), name=f"icon-{uuid.uuid4().hex[:8]}.png")


class ExchangeRateForm(forms.ModelForm):
    class Meta:
        model = ExchangeRate
        fields = ["all_per_eur", "note"]
        widgets = {"all_per_eur": forms.NumberInput(attrs={"step": "0.0001", "inputmode": "decimal"})}
