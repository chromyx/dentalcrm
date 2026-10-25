from django.apps import AppConfig


class PeopleConfig(AppConfig):
    name = "apps.people"
    label = "people"

    def ready(self):
        from apps.audit import recorder
        from apps.core.models import Tag

        from .models import Lead, LeadSource, PatientProfile, Person

        for model in (Person, Lead, PatientProfile, LeadSource, Tag):
            recorder.register(model)
