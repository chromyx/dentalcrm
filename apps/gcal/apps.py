from django.apps import AppConfig


class GcalConfig(AppConfig):
    name = "apps.gcal"
    label = "gcal"
    verbose_name = "Google Calendar"

    def ready(self):
        from apps.audit import recorder

        from .models import GoogleConnection

        recorder.register(GoogleConnection, exclude=("client_secret_encrypted", "refresh_token_encrypted", "last_sync",
                                                     "last_error", "last_error_at"))
