from celery import shared_task


@shared_task(name="clinic.whatsapp_reminders")
def whatsapp_reminders():
    """Every morning: Klinika's check-up and pay-the-rest reminders by WhatsApp. Does nothing until it is set up
    and switched on in Settings → WhatsApp."""
    from .whatsapp import send_due_reminders

    return send_due_reminders()


@shared_task(name="clinic.lab_mailbox")
def lab_mailbox():
    """1.5: file the lab's scans on the patients (off until Settings → Lab mailbox is filled)."""
    from .lab import read_mailbox

    return read_mailbox()
