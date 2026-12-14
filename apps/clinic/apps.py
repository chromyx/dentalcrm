from django.apps import AppConfig


class ClinicConfig(AppConfig):
    name = "apps.clinic"
    label = "clinic"

    def ready(self):
        from apps.audit import recorder

        from .models import (Chair, Doctor, LabMailbox, LabMessage, Message, MessagingSettings, Receipt, ScanIntake, ScanOrder,
                             WhatsAppMessage, WhatsAppSettings)

        recorder.register(Doctor, exclude=("code",))  # a short code's hash is easy to reverse: never in the history
        recorder.register(LabMailbox, exclude=("password_encrypted",))
        for model in (Receipt, WhatsAppSettings, WhatsAppMessage, LabMessage, ScanOrder, ScanIntake, Chair, MessagingSettings,
                      Message):
            recorder.register(model)
