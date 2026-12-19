from django.apps import AppConfig


class CoreConfig(AppConfig):
    name = "apps.core"
    label = "core"

    def ready(self):
        from apps.audit import recorder

        from .models import ClinicModules, ClinicPackage, ClinicSettings, ExchangeRate, Feedback, ManagedClinic, Subscription
        from .models import SupportSession, SupportVisit

        recorder.register(ClinicModules, exclude=("version", "module_changes"))
        recorder.register(ClinicPackage)
        recorder.register(ClinicSettings)
        recorder.register(ExchangeRate)
        recorder.register(Feedback)
        recorder.register(Subscription)
        recorder.register(ManagedClinic)
        recorder.register(SupportVisit, exclude=("token_hash",))
        recorder.register(SupportSession)
