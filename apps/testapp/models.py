"""Test-only models (installed only by config/settings/test.py) to exercise the shared base classes."""

from django.db import models

from apps.core.models import ArchivableModel, SampleDataMixin


class Thing(ArchivableModel, SampleDataMixin):
    name = models.CharField(max_length=50)
    api_token = models.CharField(max_length=50, blank=True)

    def __str__(self):
        return self.name


class ThingNote(SampleDataMixin):
    thing = models.ForeignKey(Thing, on_delete=models.PROTECT, related_name="notes")
    text = models.CharField(max_length=50)
