from django.apps import AppConfig


class MarketingConfig(AppConfig):
    name = "apps.marketing"
    label = "marketing"

    def ready(self):
        from apps.audit import recorder

        from .models import MetaConnection, MetaForm

        recorder.register(MetaConnection, exclude=("token_encrypted", "last_leads_sync", "last_spend_sync", "last_error",
                                                   "last_error_at"))
        recorder.register(MetaForm, exclude=("last_lead_at",))
