from django.core.files.storage import storages
from django.core.signals import setting_changed
from django.dispatch import receiver
from django.utils.functional import LazyObject, empty


class _PrivateStorage(LazyObject):
    """Looks up settings.STORAGES["private"] when first used (local folder, or a private bucket on the live server)."""

    def _setup(self):
        self._wrapped = storages["private"]


_private = _PrivateStorage()


def private_storage():
    """Storage for files that must never be publicly reachable (patient files, logo, PDFs).

    Files are only ever delivered through views that check the login; any direct bucket link is signed and expires
    after a few minutes.
    """
    return _private


@receiver(setting_changed)
def _reset(setting, **kwargs):
    if setting == "STORAGES":
        _private._wrapped = empty
