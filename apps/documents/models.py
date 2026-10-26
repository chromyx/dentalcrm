"""Patient folders (spec §9, step B4): photos, X-rays and documents in 11 standard folders.

The uploaded original is stored untouched in private storage under a random name; a small preview is made separately.
Files are only ever served through the CRM after the login check, never by a public link.
"""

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
