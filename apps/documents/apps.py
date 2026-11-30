from django.apps import AppConfig


class DocumentsConfig(AppConfig):
    name = "apps.documents"
    label = "documents"

    def ready(self):
        from apps.audit import recorder

        from .models import Document, PaperFile, PaperFilePhoto, PaperReaderKey

        recorder.register(Document, exclude=("thumbnail", "sha256"))
        recorder.register(PaperFile)
        recorder.register(PaperFilePhoto)
        recorder.register(PaperReaderKey, exclude=("key_hash", "last_used_at"))

        from . import signals  # noqa: F401
