"""KT4a spike: private files of each clinic under clinics/<schema>/ in the same folder or bucket."""
import os

from django.core.files.storage import FileSystemStorage
from django.db import connection


class ClinicPrivateStorage(FileSystemStorage):
    # shortcut: local folders only; the live bucket (django-storages S3Storage) needs the same prefix on `location`
    @property
    def base_location(self):
        return os.path.join(self._location, "clinics", connection.schema_name)

    @property
    def location(self):
        return os.path.abspath(self.base_location)
