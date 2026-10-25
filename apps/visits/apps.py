from django.apps import AppConfig


class VisitsConfig(AppConfig):
    name = "apps.visits"
    label = "visits"

    def ready(self):
        from apps.audit import recorder

        from .models import Visit, VisitItem

        for model in (Visit, VisitItem):
            recorder.register(model)
