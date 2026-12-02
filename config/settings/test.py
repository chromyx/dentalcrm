"""Automated tests."""

import tempfile
from pathlib import Path

from .base import *  # noqa: F403

INSTALLED_APPS = [*INSTALLED_APPS, "apps.testapp"]  # noqa: F405 - test-only models
PASSWORD_HASHERS =["django.contrib.auth.hashers.MD5PasswordHasher"]  # fast hashing, tests only
PRIVATE_MEDIA_ROOT = Path(tempfile.mkdtemp(prefix="dentalcrm-test-media-"))
MIDDLEWARE = [m for m in MIDDLEWARE if m != "whitenoise.middleware.WhiteNoiseMiddleware"]  # noqa: F405 - no collected static files in tests
CELERY_TASK_ALWAYS_EAGER = True
CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
CELERY_TASK_EAGER_PROPAGATES = True
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    "private": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
        "OPTIONS": {"location": PRIVATE_MEDIA_ROOT, "base_url": None},
    },
}

BACKUP_ROOT = Path(tempfile.mkdtemp(prefix="dentalcrm-test-backups-"))
STORAGES["backups"] = {"BACKEND": "django.core.files.storage.FileSystemStorage", "OPTIONS": {"location": BACKUP_ROOT, "base_url": None, "allow_overwrite": True}}
BACKUP_ENCRYPTION_KEY = "q7hRk1y2hS7Dxw0bJ3mHq1x4bQe4WJg9m2xQf6TzZ2c="  # test-only key
RESTORE_TEST_DATABASE_NAME = "dentalcrm_restore_test_pytest"
