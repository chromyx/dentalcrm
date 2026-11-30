from django.apps import AppConfig


class DocumentsConfig(AppConfig):
    name = "apps.documents"
    label = "documents"

    def ready(self):
        from apps.audit import recorder

        from .models import Document, PaperFile, PaperFilePhoto

        recorder.register(Document, exclude=("thumbnail", "sha256"))
        recorder.register(PaperFile)
        recorder.register(PaperFilePhoto)

        from . import signals  # noqa: F401
