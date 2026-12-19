from celery import shared_task


@shared_task(name="clinic.messages")
def messages():
    """N1, every 5 minutes: plan, check again and send the automatic messages to patients (off until Settings →
    Messages is switched on; real sending only with MESSAGES_LIVE=true)."""
    from .messaging import run

    from .quote_queue import refresh
    refresh()
    return run()


@shared_task(name="clinic.tell_doctor")
def tell_doctor(pk):
    """ID6: e-mail a doctor about a request outside their hours (only with MESSAGES_LIVE and an address)."""
    from .hours import tell_doctor as tell

    return tell(pk)


@shared_task(name="clinic.lab_mailbox")
def lab_mailbox():
    """1.5: file the lab's scans on the patients (off until Settings → Lab mailbox is filled)."""
    from .lab import read_mailbox

    from apps.core import subscription
    if subscription.state()[0] == "paused":
        return 0
    return read_mailbox()


@shared_task(name="clinic.fetch_transfer", autoretry_for=(OSError, ValueError, KeyError), retry_backoff=300,
             max_retries=5)
def fetch_transfer(pk):
    """A lab scan sent by WeTransfer: download its files onto the patient's Documents, next to the link."""
    from apps.core import modules

    from .scans import fetch_transfer as fetch

    if not modules.on("lab_mail"):  # A3: switched off after it was queued: the link stays on the patient
        return None
    doc = fetch(pk)
    return doc and doc.pk
