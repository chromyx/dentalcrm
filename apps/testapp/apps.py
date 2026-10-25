from django.apps import AppConfig


class TestappConfig(AppConfig):
    name = "apps.testapp"
    label = "testapp"

    def ready(self):
        from apps.audit import recorder

        from .models import Thing

        recorder.register(Thing)
