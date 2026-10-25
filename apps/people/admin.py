from django.contrib import admin

from .models import Lead, LeadSource, PatientProfile, Person

admin.site.register(LeadSource)


@admin.register(Person)
class PersonAdmin(admin.ModelAdmin):
    list_display = ("__str__", "phone", "email", "is_sample", "archived_at")
    search_fields = ("first_name", "last_name", "social_handle", "phone", "email")


admin.site.register(Lead)
admin.site.register(PatientProfile)
