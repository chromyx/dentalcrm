"""Files leave storage only when their record is permanently deleted (sample-data purge). Archiving keeps them."""

from django.db.models.signals import post_delete
from django.dispatch import receiver

from .models import Document


@receiver(post_delete, sender=Document)
def delete_files(sender, instance, **kwargs):
    for field in (instance.file, instance.thumbnail):
        if field:
            field.storage.delete(field.name)
