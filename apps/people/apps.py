from django.apps import AppConfig


class PeopleConfig(AppConfig):
    name = "apps.people"
    label = "people"

    def ready(self):
        from apps.audit import recorder
        from apps.core.models import Tag

        from .models import ContactEvent, FollowUp, Lead, LeadSource, LeadStageChange, Note, PatientProfile, Person

        for model in (Person, Lead, PatientProfile, Note, ContactEvent, FollowUp, LeadStageChange, LeadSource, Tag):
            recorder.register(model)

        from . import auto_tags

        auto_tags.connect()
