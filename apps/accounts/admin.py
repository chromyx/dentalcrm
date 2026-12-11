from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import User



def platform_only(request):
    """Django's technical admin site is Kartela's own (platform people, is_superuser), never a clinic's login (KT3)."""
    return request.user.is_active and request.user.is_superuser


admin.site.has_permission = platform_only


class KartelaUserAdmin(UserAdmin):
    list_display = ("username", "first_name", "last_name", "role", "is_active")
    fieldsets = UserAdmin.fieldsets + (("Kartela", {"fields": ("role",)}),)


admin.site.register(User, KartelaUserAdmin)
