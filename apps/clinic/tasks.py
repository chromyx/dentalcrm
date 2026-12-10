from celery import shared_task


@shared_task(name="clinic.whatsapp_reminders")
def whatsapp_reminders():
    """Every morning: Klinika's check-up and pay-the-rest reminders by WhatsApp. Does nothing until it is set up
    and switched on in Settings → WhatsApp."""
    from .whatsapp import send_due_reminders

    return send_due_reminders()
