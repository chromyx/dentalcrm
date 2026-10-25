"""People: one Person per human; a Lead (how they reached us) and a PatientProfile hang off it.

Converting a lead adds a PatientProfile to the same Person, so nothing is copied and no duplicate
person is created (spec §7). Notes, tags, photos, preventivs and visits all belong to the Person.
"""

from datetime import date

from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.core.models import ArchivableModel, SampleDataMixin, Tag
from apps.core.storage import private_storage


class LeadSource(models.Model):
    """Where a lead came from. Editable list (kept in the database, not in code)."""

    name = models.CharField(_("name"), max_length=60, unique=True)
    active = models.BooleanField(_("active"), default=True)
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["order", "name"]

    def __str__(self):
        return self.name


class Person(ArchivableModel, SampleDataMixin):
    class Language(models.TextChoices):
        ITALIAN = "it", "Italiano"
        ENGLISH = "en", "English"

    first_name = models.CharField(_("first name"), max_length=80, blank=True)
    last_name = models.CharField(_("last name"), max_length=80, blank=True)
    social_handle = models.CharField(
        _("Facebook / Instagram name"), max_length=120, blank=True,
        help_text=_("The name shown on social media, kept even after the real name is entered."),
    )
    phone = models.CharField(_("phone"), max_length=20, blank=True, db_index=True, help_text=_("With country code, e.g. +39 345 123 4567."))
    phone_alt = models.CharField(_("second phone"), max_length=20, blank=True, db_index=True)
    email = models.EmailField(_("email"), blank=True, db_index=True)
    date_of_birth = models.DateField(_("date of birth"), null=True, blank=True)
    nationality = models.CharField(_("nationality"), max_length=60, blank=True)
    preferred_language = models.CharField(
        _("preferred language"), max_length=2, choices=Language.choices, default=Language.ITALIAN,
        help_text=_("Language of this person's preventivs and documents."),
    )
    address = models.TextField(_("address"), blank=True)
    notes = models.TextField(_("notes"), blank=True)
    tags = models.ManyToManyField(Tag, blank=True, related_name="people", verbose_name=_("tags"))
    photo = models.ImageField(_("profile photo"), storage=private_storage, upload_to="people/photos/", blank=True)
    merged_into = models.ForeignKey("self", null=True, blank=True, on_delete=models.PROTECT, related_name="+")

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["last_name", "first_name", "id"]
        verbose_name = _("person")
        verbose_name_plural = _("people")

    def __str__(self):
        return self.display_name

    @property
    def full_name(self):
        return " ".join(p for p in (self.first_name, self.last_name) if p)

    @property
    def display_name(self):
        return self.full_name or self.social_handle or self.phone or self.email or f"#{self.pk}"

    @property
    def initials(self):
        parts = [p for p in (self.first_name, self.last_name) if p] or [self.display_name]
        return "".join(p[0] for p in parts[:2]).upper()

    @property
    def age(self):
        if not self.date_of_birth:
            return None
        today = date.today()
        dob = self.date_of_birth
        return today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))

    @property
    def whatsapp_url(self):
        digits = "".join(ch for ch in self.phone if ch.isdigit())
        return f"https://wa.me/{digits}" if digits else ""

    @property
    def is_patient(self):
        profile = getattr(self, "patient", None)
        return profile is not None and not profile.is_archived


class Lead(ArchivableModel, SampleDataMixin):
    """A person's arrival through a channel or campaign. A returning person can have several leads."""

    class Stage(models.TextChoices):
        NEW = "new", _("New")
        CONTACTED = "contacted", _("Contacted")
        INFO_SENT = "info_sent", _("Information sent")
        QUOTE_SENT = "quote_sent", _("Preventiv sent")
        FOLLOW_UP = "follow_up", _("Follow-up due")
        INTERESTED = "interested", _("Interested")
        BOOKED = "booked", _("Booked")
        ARRIVED = "arrived", _("Arrived")
        TREATMENT = "treatment", _("Treatment ongoing")
        COMPLETED = "completed", _("Completed")
        LOST = "lost", _("Lost")
        RETURNING = "returning", _("Returning patient")

    person = models.ForeignKey(Person, on_delete=models.PROTECT, related_name="leads")
    received_at = models.DateTimeField(_("received"), default=timezone.now)
    source = models.ForeignKey(LeadSource, null=True, blank=True, on_delete=models.PROTECT, verbose_name=_("source"))
    campaign_name = models.CharField(_("campaign"), max_length=200, blank=True)
    adset_name = models.CharField(_("ad set"), max_length=200, blank=True)
    ad_name = models.CharField(_("ad"), max_length=200, blank=True)
    external_id = models.CharField(_("external lead ID"), max_length=100, blank=True, db_index=True)
    stage = models.CharField(_("stage"), max_length=20, choices=Stage.choices, default=Stage.NEW)
    lost_reason = models.CharField(_("reason lost"), max_length=200, blank=True)
    follow_up_on = models.DateField(_("follow up on"), null=True, blank=True)
    notes = models.TextField(_("notes"), blank=True)
    converted_at = models.DateTimeField(_("became patient"), null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-received_at", "-id"]
        verbose_name = _("lead")
        verbose_name_plural = _("leads")

    def __str__(self):
        return f"{self.person.display_name} ({self.received_at:%d.%m.%Y})"


class PatientProfile(ArchivableModel, SampleDataMixin):
    class Journey(models.TextChoices):
        CONVERTED = "converted", _("Lead converted")
        INTERESTED = "interested", _("Interested")
        VISIT_PLANNED = "visit_planned", _("Visit planned")
        TRAVEL_BOOKED = "travel_booked", _("Travel booked")
        ARRIVED = "arrived", _("Arrived")
        IN_TREATMENT = "in_treatment", _("Treatment in progress")
        SECOND_VISIT = "second_visit", _("Second visit required")
        COMPLETED = "completed", _("Completed")
        RETURNING = "returning", _("Returning patient")
        INACTIVE = "inactive", _("Lost or inactive")

    person = models.OneToOneField(Person, on_delete=models.PROTECT, related_name="patient")
    converted_from_lead = models.ForeignKey(
        Lead, null=True, blank=True, on_delete=models.PROTECT, related_name="+", verbose_name=_("from lead")
    )
    journey_stage = models.CharField(_("journey"), max_length=20, choices=Journey.choices, default=Journey.CONVERTED)
    confirmed_to_come = models.BooleanField(_("confirmed to come"), default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = _("patient")
        verbose_name_plural = _("patients")

    def __str__(self):
        return self.person.display_name
