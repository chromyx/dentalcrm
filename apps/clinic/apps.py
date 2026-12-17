from django.apps import AppConfig


class ClinicConfig(AppConfig):
    name = "apps.clinic"
    label = "clinic"

    def ready(self):
        from apps.audit import recorder

        from .models import (Absence, Chair, Doctor, DoctorRequest, LabMailbox, LabMessage, MailTrouble, Message, MessagingSettings, QuoteTask, Receipt, ReceptionTask,
                             ScanIntake, ScanOrder, WaitEntry, WaitOffer, WhatsAppMessage, WhatsAppReply, WhatsAppSettings,
                             WorkingHours)

        recorder.register(Doctor, exclude=("code",))  # a short code's hash is easy to reverse: never in the history
        recorder.register(LabMailbox, exclude=("password_encrypted",))
        recorder.register(WhatsAppReply, exclude=("sender_encrypted", "blocked_number"))  # who wrote stays private
        recorder.register(MessagingSettings, exclude=("clinic_key",))  # the key of the stored number hashes
        for model in (QuoteTask, ReceptionTask, WaitEntry, WaitOffer,
                      Receipt, WhatsAppSettings, WhatsAppMessage, LabMessage, ScanOrder, ScanIntake, Chair, Message,
                      WorkingHours, Absence, DoctorRequest, MailTrouble):
            recorder.register(model)
