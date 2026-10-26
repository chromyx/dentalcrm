from django.db import models
from django.utils.translation import gettext_lazy as _


class BackupRun(models.Model):
    """One backup of the database and the private files (spec §22)."""

    class Kind(models.TextChoices):
        DAILY = "daily", _("Daily")
        MONTHLY = "monthly", _("Monthly")
        MANUAL = "manual", _("Manual")

    class Status(models.TextChoices):
        RUNNING = "running", _("Running")
        OK = "ok", _("OK")
        FAILED = "failed", _("Failed")
        PRUNED = "pruned", _("Removed (older than the retention period)")

    kind = models.CharField(_("kind"), max_length=10, choices=Kind.choices)
    status = models.CharField(_("status"), max_length=10, choices=Status.choices, default=Status.RUNNING, db_index=True)
    started_at = models.DateTimeField(_("started"), auto_now_add=True)
    finished_at = models.DateTimeField(_("finished"), null=True, blank=True)
    folder = models.CharField(max_length=200, blank=True, help_text="Relative to BACKUP_ROOT.")
    db_bytes = models.BigIntegerField(default=0)
    media_bytes = models.BigIntegerField(default=0)
    media_files = models.PositiveIntegerField(default=0)
    counts = models.JSONField(default=dict, blank=True, help_text="Rows per table at backup time, for the restore test.")
    verified_at = models.DateTimeField(_("verified"), null=True, blank=True)
    error = models.TextField(blank=True)

    class Meta:
        ordering = ["-started_at", "-id"]

    def __str__(self):
        return f"{self.get_kind_display()} {self.started_at:%Y-%m-%d %H:%M} {self.status}"

    @property
    def total_bytes(self):
        return self.db_bytes + self.media_bytes


class RestoreTest(models.Model):
    """A real restore of a backup into a separate database, compared with what was backed up."""

    class Status(models.TextChoices):
        RUNNING = "running", _("Running")
        OK = "ok", _("OK")
        FAILED = "failed", _("Failed")

    backup = models.ForeignKey(BackupRun, null=True, on_delete=models.SET_NULL, related_name="restore_tests")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.RUNNING)
    started_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    tables_checked = models.PositiveIntegerField(default=0)
    files_checked = models.PositiveIntegerField(default=0)
    error = models.TextField(blank=True)

    class Meta:
        ordering = ["-started_at", "-id"]

    def __str__(self):
        return f"Restore test {self.started_at:%Y-%m-%d %H:%M} {self.status}"


class StoredFile(models.Model):
    """One private file's content, encrypted and kept in the backup storage exactly once (step A10b).

    Named by the SHA-256 fingerprint of the original, so the same photo is never uploaded twice."""

    sha256 = models.CharField(max_length=64, unique=True)
    size = models.BigIntegerField()
    stored_at = models.DateTimeField(auto_now_add=True)

    @property
    def key(self):
        return f"objects/{self.sha256[:2]}/{self.sha256}.enc"


class BackupRunFile(models.Model):
    """Which file (by path) had which content in a given backup. Lets old copies be cleaned up safely."""

    run = models.ForeignKey(BackupRun, on_delete=models.CASCADE, related_name="files")
    path = models.CharField(max_length=500)
    stored = models.ForeignKey(StoredFile, on_delete=models.PROTECT, related_name="+")

    class Meta:
        indexes = [models.Index(fields=["run"])]


class FileFingerprint(models.Model):
    """Remembers each private file's fingerprint by size and modification time, so unchanged files are not
    read again every night."""

    path = models.CharField(max_length=500, unique=True)
    size = models.BigIntegerField()
    modified = models.DateTimeField(null=True)
    sha256 = models.CharField(max_length=64)
