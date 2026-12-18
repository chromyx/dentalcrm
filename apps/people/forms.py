from django import forms
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.core.images import profile_photo, validate_image
from apps.core.models import Tag

from . import services
from .models import ContactEvent, FollowUp, Lead, LeadSource, Note, Person

PHOTO_ACCEPT = "image/*"  # phones offer camera or gallery
PHOTO_MAX_MB = 15



def no_link(value):
    """A name is never a web address (one was pasted into both name boxes on 2026-12-17)."""
    if "://" in value or value.strip().lower().startswith("www."):
        raise ValidationError(_("This looks like a web address, not a name."))
    return value

class DuplicateCheckMixin:
    """Warns when the phone or email already belongs to someone (spec §7). The user can open the existing
    record or tick "create anyway"; merging comes in step B7."""

    duplicates = ()
    user = None  # the login: only the people it may see are listed (Staff typed a number and got hidden contacts)

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user

    def check_duplicates(self, phone, email, exclude_pk=None):
        from .access import visible_people

        found = services.find_duplicates(phone, email, exclude_pk)
        # visible_people reads only .user, which this form has; no login: the warning without names
        self.duplicates = list(visible_people(self, found)[:5]) if self.user else []
        if found.exists() and not self.cleaned_data.get("confirm_duplicate"):
            raise ValidationError(
                _("Someone with this phone number or email already exists. Open them, or tick \"Create anyway\"."),
                code="duplicate",
            )


class PersonForm(DuplicateCheckMixin, forms.ModelForm):
    new_tags = forms.CharField(
        label=_("add tags"), required=False, help_text=_("Separate with commas, e.g. Implants, VIP."),
    )
    first_note = forms.CharField(
        label=_("note"), required=False, widget=forms.Textarea(attrs={"rows": 3}),
        help_text=_("Saved as the first dated note on the file."),
    )
    confirm_duplicate = forms.BooleanField(label=_("Create anyway"), required=False)

    class Meta:
        model = Person
        fields = [
            "first_name", "last_name", "phone", "phone_alt", "email", "photo", "date_of_birth",
            "nationality", "preferred_language", "address", "message_channel", "consent_whatsapp",
            "consent_sms", "consent_email", "message_language", "social_handle", "international", "tags",
            "allergies", "medicines", "conditions", "referral_pct",
        ]
        widgets = {
            "photo": forms.FileInput(attrs={"accept": PHOTO_ACCEPT}),
            "date_of_birth": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "address": forms.Textarea(attrs={"rows": 2}),
            "allergies": forms.Textarea(attrs={"rows": 2}),
            "medicines": forms.Textarea(attrs={"rows": 2}),
            "conditions": forms.Textarea(attrs={"rows": 2}),
            "tags": forms.CheckboxSelectMultiple,
            "phone": forms.TextInput(attrs={"inputmode": "tel", "autocomplete": "off", "placeholder": "+39 345 123 4567"}),
            "phone_alt": forms.TextInput(attrs={"inputmode": "tel", "autocomplete": "off"}),
        }

    def __init__(self, *args, require_names=True, user=None, **kwargs):
        super().__init__(*args, user=user, **kwargs)
        if user is None or not (user.is_staff or user.is_superuser):
            self.fields.pop("international")  # a document setting for Admin; Staff's patients get Albanian documents
        else:
            self.fields["international"].label = _("preventivi in Italian and euro")
            self.fields["international"].help_text = _("Ticked by itself for Meta leads. Unticked: preventivi and consent forms in Albanian and lek.")
        self.fields["first_name"].required = require_names
        self.fields["last_name"].required = require_names
        self.fields["tags"].queryset = Tag.objects.all()
        if not self.instance.pk:
            self.fields.pop("tags")  # new records: type tags in "add tags"
        else:
            self.fields.pop("first_note")  # existing records: notes are added on the file
        self.fields["message_channel"].required = False

    def clean_first_name(self):
        return no_link(self.cleaned_data.get("first_name") or "")

    def clean_last_name(self):
        return no_link(self.cleaned_data.get("last_name") or "")

    def clean_message_channel(self):  # N1: a page without the box keeps WhatsApp first
        return self.cleaned_data.get("message_channel") or "whatsapp"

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
            if note := self.cleaned_data.get("first_note", "").strip():
                Note.objects.create(person=person, text=note, is_sample=person.is_sample)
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
    international = forms.BooleanField(label=_("preventivi in Italian and euro"), required=False, initial=True,
                                       help_text=_("Untick for an Albanian lead: Albanian and lek."))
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
            phone=data["phone"], email=data["email"], international=data["international"],
        )
        if data["notes"].strip():
            Note.objects.create(person=person, text=data["notes"].strip())
        if data["follow_up_on"]:
            services.add_follow_up(person, data["follow_up_on"], str(_("First contact")))
        return Lead.objects.create(
            person=person, source=data["source"], campaign_name=data["campaign_name"], received_at=data["received_at"],
        )


class ConvertLeadForm(forms.Form):
    first_name = forms.CharField(label=_("first name"), max_length=80)
    last_name = forms.CharField(label=_("last name"), max_length=80)

    def clean_first_name(self):
        return no_link(self.cleaned_data["first_name"])

    def clean_last_name(self):
        return no_link(self.cleaned_data["last_name"])


class NoteForm(forms.ModelForm):
    class Meta:
        model = Note
        fields = ["text", "pinned"]
        widgets = {"text": forms.Textarea(attrs={"rows": 3})}


class LogContactForm(forms.Form):
    """One quick form after any call, WhatsApp or message: what happened, and when to follow up."""

    FOLLOW_UP_CHOICES = [
        ("", _("No follow-up")), ("1", _("Tomorrow")), ("2", _("In 2 days")), ("7", _("In a week")), ("date", _("Pick a date")),
    ]

    channel = forms.ChoiceField(label=_("how"), choices=ContactEvent.Channel.choices, widget=forms.RadioSelect,
                                initial=ContactEvent.Channel.WHATSAPP)
    outcome = forms.ChoiceField(label=_("result"), choices=ContactEvent.Outcome.choices, widget=forms.RadioSelect,
                                initial=ContactEvent.Outcome.REACHED)
    summary = forms.CharField(label=_("what was said"), required=False, widget=forms.Textarea(attrs={"rows": 3}))
    follow_up = forms.ChoiceField(label=_("next follow-up"), choices=FOLLOW_UP_CHOICES, required=False, widget=forms.RadioSelect)
    follow_up_date = forms.DateField(label=_("follow-up date"), required=False, widget=forms.DateInput(attrs={"type": "date"}))
    follow_up_reason = forms.CharField(label=_("follow-up reason"), max_length=200, required=False)
    stage = forms.ChoiceField(label=_("lead stage"), required=False)
    lost_reason = forms.CharField(label=_("why lost"), max_length=200, required=False)
    at = forms.DateTimeField(label=_("when"), initial=timezone.now, help_text=_("Change only to record an earlier contact."),
                             widget=forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"))

    def __init__(self, *args, lead=None, **kwargs):
        super().__init__(*args, **kwargs)
        if lead is None:
            self.fields.pop("stage")
            self.fields.pop("lost_reason")
        else:
            self.fields["stage"].choices = [("", _("Keep: %(stage)s") % {"stage": lead.get_stage_display()})] + list(Lead.Stage.choices)

    def clean(self):
        cleaned = super().clean()
        choice = cleaned.get("follow_up")
        if choice == "date" and not cleaned.get("follow_up_date"):
            self.add_error("follow_up_date", _("Pick the follow-up date."))
        if cleaned.get("stage") == Lead.Stage.LOST and not cleaned.get("lost_reason", "").strip():
            self.add_error("lost_reason", _("Say why the lead was lost."))
        return cleaned

    def next_follow_up_date(self):
        choice = self.cleaned_data.get("follow_up")
        if choice == "date":
            return self.cleaned_data["follow_up_date"]
        if choice and choice.isdigit():
            return timezone.localdate() + timezone.timedelta(days=int(choice))
        return None


class FollowUpForm(forms.ModelForm):
    class Meta:
        model = FollowUp
        fields = ["kind", "due_on", "time", "reason"]
        widgets = {"due_on": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
                   "time": forms.TimeInput(attrs={"type": "time"}, format="%H:%M")}
        labels = {"due_on": _("date")}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["kind"].required = False  # plain follow-up unless a call is chosen

    def clean_kind(self):
        return self.cleaned_data.get("kind") or FollowUp.Kind.FOLLOW_UP

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("kind") in (FollowUp.Kind.VIDEO, FollowUp.Kind.CALL) and not cleaned.get("time"):
            self.add_error("time", _("A call needs a time."))
        return cleaned


class ContactEditForm(forms.ModelForm):
    """Correcting a logged contact (spec §15: manual correction of contact dates)."""

    class Meta:
        model = ContactEvent
        fields = ["at", "channel", "outcome", "summary"]
        widgets = {"at": forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
                   "summary": forms.Textarea(attrs={"rows": 3})}
