"""KT4a spike: today's test settings with django-tenants (one schema per clinic). Not used by the program."""
from .test import *  # noqa: F403

SHARED_APPS = ["django_tenants", "apps.tenancy", "django.contrib.contenttypes", "django.contrib.staticfiles"]
TENANT_APPS = [a for a in INSTALLED_APPS if a not in ("django.contrib.staticfiles",)]  # noqa: F405 - logins, history, everything
INSTALLED_APPS = SHARED_APPS + [a for a in TENANT_APPS if a not in SHARED_APPS]
TENANT_MODEL = "tenancy.Clinic"
TENANT_DOMAIN_MODEL = "tenancy.Domain"
DATABASES["default"]["ENGINE"] = "django_tenants.postgresql_backend"  # noqa: F405
DATABASE_ROUTERS = ["django_tenants.routers.TenantSyncRouter"]
MIDDLEWARE = ["django_tenants.middleware.main.TenantMainMiddleware", *MIDDLEWARE]  # noqa: F405
ALLOWED_HOSTS = ["testserver", ".localhost"]
STORAGES["private"]["BACKEND"] = "apps.tenancy.storage.ClinicPrivateStorage"  # noqa: F405
