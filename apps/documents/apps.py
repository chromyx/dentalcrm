from django.apps import AppConfig


class DocumentsConfig(AppConfig):
    name = "apps.documents"
    label = "documents"

    def ready(self):
        from apps.audit import recorder

        from .models import Document

        recorder.register(Document, exclude=("thumbnail", "sha256"))

        from . import signals  # noqa: F401
