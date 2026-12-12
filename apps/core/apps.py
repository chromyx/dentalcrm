from django.apps import AppConfig


class CoreConfig(AppConfig):
    name = "apps.core"
    label = "core"

    def ready(self):
        from apps.audit import recorder

        from .models import ClinicPackage, ClinicSettings, ExchangeRate, Feedback, ManagedClinic, Subscription

        recorder.register(ClinicPackage)
        recorder.register(ClinicSettings)
        recorder.register(ExchangeRate)
        recorder.register(Feedback)
        recorder.register(Subscription)
        recorder.register(ManagedClinic)
