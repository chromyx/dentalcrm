from django import forms
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.core.images import profile_photo, validate_image
from apps.core.models import Tag

from . import services
from .models import Lead, LeadSource, Person

PHOTO_ACCEPT = "image/*"  # phones offer camera or gallery
PHOTO_MAX_MB = 15


class DuplicateCheckMixin:
    """Warns when the phone or email already belongs to someone (spec §7). The user can open the existing
    record or tick "create anyway"; merging comes in step B7."""

    duplicates = ()

    def check_duplicates(self, phone, email, exclude_pk=None):
        self.duplicates = list(services.find_duplicates(phone, email, exclude_pk)[:5])
        if self.duplicates and not self.cleaned_data.get("confirm_duplicate"):
            raise ValidationError(
                _("Someone with this phone number or email already exists. Open them, or tick \"Create anyway\"."),
                code="duplicate",
            )


class PersonForm(DuplicateCheckMixin, forms.ModelForm):
    new_tags = forms.CharField(
        label=_("add tags"), required=False, help_text=_("Separate with commas, e.g. Implants, VIP."),
    )
    confirm_duplicate = forms.BooleanField(label=_("Create anyway"), required=False)

    class Meta:
        model = Person
        fields = [
            "first_name", "last_name", "phone", "phone_alt", "email", "photo", "date_of_birth",
            "nationality", "preferred_language", "address", "social_handle", "tags", "notes",
        ]
        widgets = {
            "photo": forms.FileInput(attrs={"accept": PHOTO_ACCEPT}),
            "date_of_birth": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "address": forms.Textarea(attrs={"rows": 2}),
            "notes": forms.Textarea(attrs={"rows": 3}),
            "tags": forms.CheckboxSelectMultiple,
            "phone": forms.TextInput(attrs={"inputmode": "tel", "autocomplete": "off", "placeholder": "+39 345 123 4567"}),
            "phone_alt": forms.TextInput(attrs={"inputmode": "tel", "autocomplete": "off"}),
        }

    def __init__(self, *args, require_names=True, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["first_name"].required = require_names
        self.fields["last_name"].required = require_names
        self.fields["tags"].queryset = Tag.objects.all()
        if not self.instance.pk:
            self.fields.pop("tags")  # new records: type tags in "add tags"

    def clean_phone(self):
        return services.normalize_phone(self.cleaned_data.get("phone"))

    def clean_phone_alt(self):
        return services.normalize_phone(self.cleaned_data.get("phone_alt"))

    def clean_photo(self):
        photo = self.cleaned_data.get("photo")
        if photo and hasattr(photo, "content_type"):  # a new upload, not the existing file
            validate_image(photo, PHOTO_MAX_MB)
            return profile_photo(photo)
        return photo

    def clean(self):
        cleaned = super().clean()
        if not self.errors and not (cleaned.get("first_name") or cleaned.get("phone") or cleaned.get("email")):
            raise ValidationError(_("Enter at least a name, phone or email."))
        if not self.errors:
            self.check_duplicates(cleaned.get("phone"), cleaned.get("email"), self.instance.pk)
        return cleaned

    def save(self, commit=True):
        old_photo = Person.all_objects.filter(pk=self.instance.pk).values_list("photo", flat=True).first()
        person = super().save(commit=commit)
        if commit:
            for name in self.cleaned_data.get("new_tags", "").split(","):
                if name.strip():
                    person.tags.add(Tag.get_or_create_by_name(name))
            if old_photo and old_photo != person.photo.name:
                person.photo.storage.delete(old_photo)
        return person


class LeadForm(DuplicateCheckMixin, forms.Form):
    name = forms.CharField(
        label=_("name or Facebook name"), max_length=120,
        help_text=_("Type it as it appears, e.g. marco.rossi_92. You can correct it when the lead becomes a patient."),
    )
    phone = forms.CharField(label=_("phone"), required=False, widget=forms.TextInput(attrs={"inputmode": "tel", "placeholder": "+39 345 123 4567"}))
    email = forms.EmailField(label=_("email"), required=False)
    source = forms.ModelChoiceField(label=_("source"), queryset=LeadSource.objects.filter(active=True), required=False)
    campaign_name = forms.CharField(label=_("campaign"), max_length=200, required=False)
    received_at = forms.DateTimeField(
        label=_("received"), initial=timezone.now,
        widget=forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
    )
    follow_up_on = forms.DateField(label=_("follow up on"), required=False, widget=forms.DateInput(attrs={"type": "date"}))
    notes = forms.CharField(label=_("notes"), required=False, widget=forms.Textarea(attrs={"rows": 3}))
    confirm_duplicate = forms.BooleanField(label=_("Create anyway"), required=False)

    def clean_phone(self):
        return services.normalize_phone(self.cleaned_data.get("phone"))

    def clean(self):
        cleaned = super().clean()
        if not self.errors:
            self.check_duplicates(cleaned.get("phone"), cleaned.get("email"))
        return cleaned

    @transaction.atomic
    def save(self):
        data = self.cleaned_data
        first, last, looks_like_username = services.name_from_handle(data["name"])
        person = Person.objects.create(
            first_name="" if looks_like_username else first,
            last_name="" if looks_like_username else last,
            social_handle=data["name"] if looks_like_username else "",
            phone=data["phone"], email=data["email"],
        )
        return Lead.objects.create(
            person=person, source=data["source"], campaign_name=data["campaign_name"],
            received_at=data["received_at"], follow_up_on=data["follow_up_on"], notes=data["notes"],
        )


class ConvertLeadForm(forms.Form):
    first_name = forms.CharField(label=_("first name"), max_length=80)
    last_name = forms.CharField(label=_("last name"), max_length=80)
