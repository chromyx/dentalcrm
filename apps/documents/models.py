"""Patient folders (spec §9, step B4): photos, X-rays and documents in 11 standard folders.

The uploaded original is stored untouched in private storage under a random name; a small preview is made separately.
Files are only ever served through the CRM after the login check, never by a public link.
"""

from datetime import timedelta

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.core.models import ArchivableModel, SampleDataMixin
from apps.core.storage import private_storage


class Document(ArchivableModel, SampleDataMixin):
    class Folder(models.TextChoices):
        BEFORE = "before", _("Before photos")
        AFTER = "after", _("After photos")
        XRAY = "xray", _("X-rays and scans")
        MEDICAL = "medical", _("Medical history")
        CONSENT = "consent", _("Consent forms")
        QUOTATIONS = "quotations", _("Quotations")
        REPORTS = "reports", _("Treatment reports")
        PRESCRIPTIONS = "prescriptions", _("Prescriptions")
        TRAVEL = "travel", _("Travel")
        PAYMENTS = "payments", _("Payments and receipts")
        OTHER = "other", _("Other")

    person = models.ForeignKey("people.Person", on_delete=models.PROTECT, related_name="documents")
    folder = models.CharField(_("folder"), max_length=15, choices=Folder.choices, db_index=True)
    file = models.FileField(_("file"), storage=private_storage, upload_to="documents/", blank=True)
    # A scan or X-ray kept elsewhere (the scanner's or lab's viewer), saved as a link instead of a file
    link = models.URLField(_("link"), max_length=1000, blank=True)
    thumbnail = models.ImageField(storage=private_storage, upload_to="documents/previews/", blank=True)
    original_filename = models.CharField(_("original file name"), max_length=255, blank=True)
    content_type = models.CharField(max_length=60)
    size = models.PositiveBigIntegerField(default=0)
    sha256 = models.CharField(max_length=64, db_index=True)
    taken_on = models.DateField(_("photo or document date"), null=True, blank=True,
                                help_text=_("Filled in from the camera when the photo has it."))
    visit = models.ForeignKey("visits.Visit", null=True, blank=True, on_delete=models.SET_NULL, related_name="documents",
                              verbose_name=_("visit"))
    notes = models.CharField(_("notes"), max_length=250, blank=True)
    uploaded_at = models.DateTimeField(_("uploaded"), auto_now_add=True)

    class Meta:
        ordering = ["-taken_on", "-uploaded_at", "-id"]
        verbose_name = _("document")
        verbose_name_plural = _("documents")

    def __str__(self):
        return self.original_filename or self.file.name or self.link

    @property
    def is_link(self):
        return bool(self.link)

    @property
    def link_host(self):
        from urllib.parse import urlsplit

        return urlsplit(self.link).netloc if self.link else ""

    @property
    def is_image(self):
        return self.content_type.startswith("image/")

    @property
    def is_pdf(self):
        return self.content_type == "application/pdf"


class PaperFile(ArchivableModel):
    """An old paper patient file waiting to be read, reviewed and approved into the CRM."""

    class Status(models.TextChoices):
        WAITING = "waiting", _("Waiting")
        READ = "read", _("Read")
        APPROVED = "approved", _("Approved")
        SKIPPED = "skipped", _("Skipped")

    status = models.CharField(_("status"), max_length=15, choices=Status.choices, default=Status.WAITING, db_index=True)
    is_loose = models.BooleanField(_("loose photos"), default=False)
    fields_read = models.JSONField(_("read fields"), default=dict, blank=True)
    fields_approved = models.JSONField(_("approved fields"), default=dict, blank=True)
    unsure = models.TextField(_("unsure"), blank=True)
    person = models.ForeignKey(
        "people.Person",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="paper_files",
        verbose_name=_("patient"),
    )
    created_at = models.DateTimeField(_("created"), auto_now_add=True)
    updated_at = models.DateTimeField(_("updated"), auto_now=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        verbose_name = _("paper file")
        verbose_name_plural = _("paper files")

    def __str__(self):
        return f"Paper file #{self.pk} ({self.get_status_display()})"


class PaperFilePhoto(ArchivableModel):
    """A single photo belonging to a PaperFile, kept in private storage."""

    class Kind(models.TextChoices):
        CARD = "card", _("Card")
        PREVENTIV = "preventiv", _("Preventiv")
        OTHER = "other", _("Other")

    paper_file = models.ForeignKey(
        PaperFile,
        on_delete=models.CASCADE,
        related_name="photos",
        verbose_name=_("paper file"),
    )
    file = models.FileField(_("file"), storage=private_storage, upload_to="paper_files/")
    order = models.PositiveIntegerField(_("order"), default=0)
    kind = models.CharField(_("kind"), max_length=15, choices=Kind.choices, default=Kind.CARD)
    original_filename = models.CharField(_("original file name"), max_length=255, blank=True)
    sha256 = models.CharField(max_length=64, blank=True, db_index=True)  # of the upload: the same photo is stored once
    created_at = models.DateTimeField(_("created"), auto_now_add=True)

    class Meta:
        ordering = ["order", "id"]
        verbose_name = _("paper file photo")
        verbose_name_plural = _("paper file photos")

    def __str__(self):
        return self.original_filename or self.file.name or f"Photo #{self.pk}"


class PaperReaderKey(ArchivableModel):
    """A key that lets the AI reader fetch the next batch and send results without the Owner login (Old paper files).

    Only a fingerprint (SHA-256) of the key is stored; the key itself is shown once. It can do nothing else: no
    patients, no review, no approval. Turning it off archives it."""

    key_hash = models.CharField(max_length=64, unique=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+",
                                   verbose_name=_("created by"))
    created_at = models.DateTimeField(_("created"), auto_now_add=True)
    last_used_at = models.DateTimeField(_("last used"), null=True, blank=True)

    LIFETIME = timedelta(hours=24)  # a forgotten key must not open patient photos for ever

    class Meta:
        verbose_name = _("paper reader key")
        verbose_name_plural = _("paper reader keys")

    @property
    def expires_at(self):
        return self.created_at + self.LIFETIME

    def __str__(self):
        return f"Paper reader key #{self.pk}"
