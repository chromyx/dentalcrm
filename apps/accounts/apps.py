from django.apps import AppConfig


class AccountsConfig(AppConfig):
    name = "apps.accounts"
    label = "accounts"

    def ready(self):
        from apps.audit import recorder

        from .models import User

        recorder.register(User, exclude=("password", "last_login"))
