"""Saving a visit moves the patient's journey forward (B1)."""

from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import Visit


@receiver(post_save, sender=Visit)
def visit_saved(sender, instance, **kwargs):
    from apps.people.services import refresh_journey

    refresh_journey(instance.person)
