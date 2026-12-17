from django.apps import AppConfig


class PeopleConfig(AppConfig):
    name = "apps.people"
    label = "people"

    def ready(self):
        from apps.audit import recorder
        from apps.core.models import Tag

        from .models import ContactEvent, FollowUp, ImportRow, Lead, LeadSource, NotDuplicate, PatientProfile, Person

        # Not recorded: notes (Meta answers land there too) and lead stage moves (the lead keeps its own stage history)
        recorder.register(Person, exclude=("last_contacted_at",))
        recorder.register(Lead, exclude=("stage",))
        for model in (PatientProfile, ContactEvent, FollowUp, LeadSource, Tag, ImportRow, NotDuplicate):
            recorder.register(model)

        from . import auto_tags

        auto_tags.connect()
