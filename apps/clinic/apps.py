from django.apps import AppConfig


class ClinicConfig(AppConfig):
    name = "apps.clinic"
    label = "clinic"

    def ready(self):
        from apps.audit import recorder

        from .models import Doctor, Receipt

        for model in (Doctor, Receipt):
            recorder.register(model)
