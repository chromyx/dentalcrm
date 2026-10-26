"""Google Calendar (step D4): the CRM's visits, appointments, calls and flights shown in the clinic's Google Calendar.

One way only: the CRM is where things are planned; Google shows them on every phone. A sync every few minutes makes
the calendar match the CRM (adds, changes, removes). Setup guide: docs/GOOGLE_CALENDAR.md.
"""

from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.core import secrets


class GoogleConnection(models.Model):
    """The clinic's one connection to Google. Only one row exists."""

    class Names(models.TextChoices):
        INITIALS = "initials", _("Initials only (e.g. G.B.)")
        FULL = "full", _("Full name")

    client_id = models.CharField(_("OAuth client ID"), max_length=200, blank=True)
    client_secret_encrypted = models.TextField(blank=True)
    refresh_token_encrypted = models.TextField(blank=True)
    account_email = models.CharField(max_length=200, blank=True)
    calendar_id = models.CharField(max_length=300, blank=True)
    calendar_name = models.CharField(max_length=200, blank=True)
    names = models.CharField(_("patient names in events"), max_length=10, choices=Names.choices, default=Names.INITIALS)
    # Calendar feed (any calendar app subscribes to a secret link; apps/gcal/feed.py). Empty = no feed yet.
    feed_token = models.CharField(max_length=64, blank=True)
    active = models.BooleanField(_("sync is on"), default=True)
    last_sync = models.DateTimeField(null=True, blank=True)
    last_error = models.TextField(blank=True)
    last_error_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return self.calendar_name or "Google Calendar"

    @classmethod
    def get(cls):
        obj, _created = cls.objects.get_or_create(pk=1)
        return obj

    @property
    def client_secret(self):
        return secrets.decrypt(self.client_secret_encrypted)

    @property
    def refresh_token(self):
        return secrets.decrypt(self.refresh_token_encrypted)

    @property
    def is_connected(self):
        return bool(self.refresh_token and self.calendar_id)


class GoogleEvent(models.Model):
    """Which Google event shows which CRM item, and what was last sent (so unchanged items are not sent again)."""

    key = models.CharField(max_length=60, unique=True)  # e.g. "appointment:12", "visit:3", "call:8", "flight:5"
    google_id = models.CharField(max_length=300)
    fingerprint = models.CharField(max_length=64)
    updated_at = models.DateTimeField(default=timezone.now)

    def __str__(self):
        return self.key
