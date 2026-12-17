"""People: one Person per human; a Lead (how they reached us) and a PatientProfile hang off it.

Converting a lead adds a PatientProfile to the same Person, so nothing is copied and no duplicate
person is created (spec §7). Notes, tags, photos, preventivs and visits all belong to the Person.
"""

from datetime import date

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from django.utils.translation import ngettext

from apps.core.models import ActiveManager, ArchivableModel, SampleDataMixin, Tag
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
    exported_at = models.DateTimeField(null=True, blank=True,
                                       help_text="Last time this person went out in a leads Excel (the Owner sees % on the avatar).")
    owner_only = models.BooleanField(default=False, db_index=True,
                                     help_text="Came only from an Older lead: Admin and Staff never see this person.")
    # Owner, 2026-12-11: Meta leads are international; Klinika, scanned paper files and everyone else are local.
    # Staff only ever see local people; local patients never "arrive" (they don't fly in).
    international = models.BooleanField(_("international patient"), default=False, db_index=True,
                                        help_text=_("Comes from abroad (e.g. from a Meta lead). Staff never see international patients."))
    preferred_language = models.CharField(
        _("preferred language"), max_length=2, choices=Language.choices, default=Language.ITALIAN,
        help_text=_("Language of this person's preventivi and documents."),
    )
    address = models.TextField(_("address"), blank=True)
    # N1: automatic messages only on a channel the patient agreed to (unticking stops what is still waiting)
    message_channel = models.CharField(_("messages preferably by"), max_length=10, default="whatsapp",
                                       choices=[("whatsapp", "WhatsApp"), ("sms", "SMS"), ("email", _("e-mail"))])
    consent_whatsapp = models.BooleanField(_("agrees to messages by WhatsApp"), default=False)
    consent_sms = models.BooleanField(_("agrees to messages by SMS"), default=False)
    consent_email = models.BooleanField(_("agrees to messages by e-mail"), default=False)
    message_language = models.CharField(_("language of messages"), max_length=2, blank=True,
                                        choices=[("sq", "Shqip"), ("it", "Italiano"), ("en", "English")],
                                        help_text=_("Empty: Albanian for local patients, else the preferred language."))
    # Owner, 2026-12-12: set on the patient when another doctor works on them: that doctor owes the patient's own
    # doctor (the doctor of their first visit) this % of what the patient paid for that work. Empty = nothing owed.
    referral_pct = models.DecimalField(
        _("for the patient's own doctor (%)"), max_digits=5, decimal_places=2, null=True, blank=True,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
        help_text=_("When another doctor works on this patient, they owe this percent of what the patient paid for that work "
                    "to the patient's own doctor (the doctor of the first visit). Empty = nothing owed."))
    # Medical history (dental record, plan 2026-12-11 Part 3): shown to whoever treats the patient.
    allergies = models.TextField(_("allergies"), blank=True, help_text=_("e.g. penicillin, latex, anaesthetic. Shown in red on the file and in Klinika."))
    medicines = models.TextField(_("medicines taken"), blank=True)
    conditions = models.TextField(_("illnesses and conditions"), blank=True,
                                  help_text=_("e.g. diabetes, heart problems, blood thinners, pregnancy."))
    tags = models.ManyToManyField(Tag, blank=True, related_name="people", verbose_name=_("tags"))
    photo = models.ImageField(_("profile photo"), storage=private_storage, upload_to="people/photos/", blank=True)
    merged_into = models.ForeignKey("self", null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    last_contacted_at = models.DateTimeField(_("last contacted"), null=True, blank=True, db_index=True)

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
    def days_since_contact(self):
        if not self.last_contacted_at:
            return None
        return (timezone.now() - self.last_contacted_at).days

    @property
    def is_patient(self):
        profile = getattr(self, "patient", None)
        return profile is not None and not profile.is_archived


class LeadManager(ActiveManager):
    """Leads everyone works with: not archived, and not Older (those are the Owner's: `Lead.with_older`)."""

    def get_queryset(self):
        return super().get_queryset().filter(is_older=False)


class Lead(ArchivableModel, SampleDataMixin):
    """A person's arrival through a channel or campaign. A returning person can have several leads."""

    objects = LeadManager()
    with_older = ActiveManager()
    all_objects = models.Manager()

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
    # Meta attribution (E2): ids keep working when names change in Ads Manager; platform fb / ig.
    campaign_id = models.CharField(max_length=40, blank=True, db_index=True)
    adset_id = models.CharField(max_length=40, blank=True)
    ad_id = models.CharField(max_length=40, blank=True)
    form_id = models.CharField(max_length=40, blank=True)
    platform = models.CharField(max_length=10, blank=True)
    stage = models.CharField(_("stage"), max_length=20, choices=Stage.choices, default=Stage.NEW)
    lost_reason = models.CharField(_("reason lost"), max_length=200, blank=True)
    notes = models.TextField(_("notes"), blank=True)
    converted_at = models.DateTimeField(_("became patient"), null=True, blank=True)
    form_answers = models.JSONField(default=dict, blank=True, help_text="Every question of the Meta form and its answer.")
    is_old = models.BooleanField(_("old lead"), default=False, db_index=True,
                                 help_text=_("Arrived before the CRM started: kept apart from the daily lists."))
    is_older = models.BooleanField(_("older lead"), default=False, db_index=True,
                                   help_text=_("From the Owner's Meta files, not a Dream Dental form: only the Owner sees it."))
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-received_at", "-id"]
        verbose_name = _("lead")
        verbose_name_plural = _("leads")

    def __str__(self):
        return f"{self.person.display_name} ({self.received_at:%d.%m.%Y})"


class Note(ArchivableModel, SampleDataMixin):
    """A dated note on a person's file. Pinned notes always show first (spec §7, §8)."""

    person = models.ForeignKey(Person, on_delete=models.PROTECT, related_name="person_notes")
    text = models.TextField(_("note"))
    pinned = models.BooleanField(_("pinned"), default=False)
    created_at = models.DateTimeField(_("written"), default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-pinned", "-created_at", "-id"]
        verbose_name = _("note")
        verbose_name_plural = _("notes")

    def __str__(self):
        return self.text[:60]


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


class LeadStageChange(models.Model):
    """Every move of a lead between stages, recorded automatically by services.change_stage()."""

    lead = models.ForeignKey(Lead, on_delete=models.CASCADE, related_name="stage_changes")
    from_stage = models.CharField(max_length=20, choices=Lead.Stage.choices, blank=True)
    to_stage = models.CharField(max_length=20, choices=Lead.Stage.choices)
    at = models.DateTimeField(default=timezone.now)
    note = models.CharField(max_length=250, blank=True)

    class Meta:
        ordering = ["-at", "-id"]

    def __str__(self):
        return f"{self.get_from_stage_display() or '—'} → {self.get_to_stage_display()}"


class ContactEvent(ArchivableModel, SampleDataMixin):
    """One contact with a person: a call, a WhatsApp, an email... (spec §7, §15, §16)."""

    class Channel(models.TextChoices):
        WHATSAPP = "whatsapp", "WhatsApp"
        CALL = "call", _("Phone call")
        EMAIL = "email", _("Email")
        SMS = "sms", "SMS"
        SOCIAL = "social", _("Facebook / Instagram message")
        VIDEO = "video", _("Video call")
        IN_PERSON = "in_person", _("In person")
        OTHER = "other", _("Other")

    class Outcome(models.TextChoices):
        REACHED = "reached", _("Spoke with them")
        NO_ANSWER = "no_answer", _("No answer")
        LEFT_MESSAGE = "left_message", _("Left a message")
        INTERESTED = "interested", _("Interested")
        NOT_INTERESTED = "not_interested", _("Not interested")
        BOOKED = "booked", _("Booked a visit")
        REPLIED = "replied", _("They contacted us")

    class Source(models.TextChoices):
        MANUAL = "manual", _("Entered by hand")
        SYNCED = "synced", _("Synced from an integration")

    person = models.ForeignKey(Person, on_delete=models.PROTECT, related_name="contacts")
    at = models.DateTimeField(_("when"), default=timezone.now)
    channel = models.CharField(_("channel"), max_length=12, choices=Channel.choices, default=Channel.WHATSAPP)
    outcome = models.CharField(_("result"), max_length=15, choices=Outcome.choices, default=Outcome.REACHED)
    summary = models.TextField(_("summary"), blank=True)
    source = models.CharField(max_length=8, choices=Source.choices, default=Source.MANUAL)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-at", "-id"]
        verbose_name = _("contact")
        verbose_name_plural = _("contacts")

    def __str__(self):
        return f"{self.get_channel_display()} · {self.get_outcome_display()}"


class FollowUp(ArchivableModel, SampleDataMixin):
    """A reminder to contact someone on a date. Shown on the Today page until done (spec §15).

    `rule_key` makes automatic follow-ups idempotent: the same rule never creates the same reminder twice.
    """

    class Status(models.TextChoices):
        OPEN = "open", _("To do")
        DONE = "done", _("Done")
        CANCELLED = "cancelled", _("Cancelled")

    class Kind(models.TextChoices):
        FOLLOW_UP = "follow_up", _("Follow-up")
        CALL = "call", _("Phone call")
        VIDEO = "video", _("Video call")

    person = models.ForeignKey(Person, on_delete=models.PROTECT, related_name="follow_ups")
    kind = models.CharField(_("type"), max_length=10, choices=Kind.choices, default=Kind.FOLLOW_UP)
    due_on = models.DateField(_("due"))
    time = models.TimeField(_("time"), null=True, blank=True, help_text=_("Optional. With a time it shows in Today's schedule."))
    reason = models.CharField(_("reason"), max_length=200, blank=True)
    status = models.CharField(_("status"), max_length=10, choices=Status.choices, default=Status.OPEN, db_index=True)
    done_at = models.DateTimeField(_("done"), null=True, blank=True)
    result = models.CharField(_("result"), max_length=250, blank=True)
    rule_key = models.CharField(max_length=120, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["due_on", "time", "id"]
        verbose_name = _("follow-up")
        verbose_name_plural = _("follow-ups")
        constraints = [
            models.UniqueConstraint(fields=["rule_key"], condition=~models.Q(rule_key=""), name="followup_rule_key_unique"),
        ]

    def __str__(self):
        return f"{self.due_on:%d.%m.%Y} {self.reason}".strip()

    @property
    def is_overdue(self):
        return self.status == self.Status.OPEN and self.due_on < timezone.localdate()

    @property
    def is_today(self):
        return self.due_on == timezone.localdate()

    @property
    def when(self):
        """"Today", "Tomorrow", "In 3 days", "3 days late": how far the date is, at a glance."""
        days = (self.due_on - timezone.localdate()).days
        if days == 0:
            return _("Today")
        if days == 1:
            return _("Tomorrow")
        if days > 1:
            return _("In %(n)s days") % {"n": days}
        return ngettext("%(n)s day late", "%(n)s days late", -days) % {"n": -days}


class ImportRow(models.Model):
    """K1b: one row of a patient list imported from Excel/CSV, remembered by what it says (fingerprint), so importing
    the same list again changes nothing. A row whose patient may already be in the CRM by a shared phone, e-mail or
    name alone waits for a person (duplicate review): never attached silently."""

    class Status(models.TextChoices):
        CREATED = "created", _("New patient")
        MATCHED = "matched", _("Same patient (name and date of birth or e-mail)")
        REVIEW = "review", _("To check")
        LINKED = "linked", _("Joined by hand")
        SKIPPED = "skipped", _("Set aside")

    fingerprint = models.CharField(max_length=64, unique=True)
    number = models.PositiveIntegerField(default=0)  # the row in the file it came from
    data = models.JSONField(default=dict)  # the cleaned row (names, phone, e-mail, address, date of birth…)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.REVIEW)
    reason = models.CharField(max_length=200, blank=True)
    person = models.ForeignKey(Person, null=True, blank=True, on_delete=models.PROTECT, related_name="import_rows")
    created_at = models.DateTimeField(auto_now_add=True)
    resolved_at = models.DateTimeField(null=True, blank=True)
    resolved_by = models.ForeignKey("accounts.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ["-created_at", "number"]
        verbose_name = _("imported row")
        verbose_name_plural = _("imported rows")

    def __str__(self):
        return f"{self.data.get('first_name', '')} {self.data.get('last_name', '')}".strip()


class NotDuplicate(models.Model):
    """K1b: a person said these two files are two people (e.g. a family sharing a phone): no longer suggested."""

    first = models.ForeignKey(Person, on_delete=models.CASCADE, related_name="+")
    second = models.ForeignKey(Person, on_delete=models.CASCADE, related_name="+")
    decided_by = models.ForeignKey("accounts.User", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    decided_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["first", "second"], name="one_decision_per_pair")]
