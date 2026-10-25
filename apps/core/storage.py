from django.core.files.storage import storages


def private_storage():
    """Storage for files that must never be publicly reachable (patient files, logo originals).

    Local disk in development, a private bucket in production (configured in settings.STORAGES["private"]).
    Files are only ever delivered through views that check the login.
    """
    return storages["private"]
