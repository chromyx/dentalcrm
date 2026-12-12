"""KT4a spike: the platform part (public schema). One Clinic = one PostgreSQL schema with every app of today."""
from django.db import models
from django_tenants.models import DomainMixin, TenantMixin


class Clinic(TenantMixin):
    name = models.CharField(max_length=200)
    created_at = models.DateTimeField(auto_now_add=True)
    auto_create_schema = True  # saving a new clinic creates its schema and runs every migration in it


class Domain(DomainMixin):
    pass
