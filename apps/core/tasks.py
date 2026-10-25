from celery import shared_task


@shared_task(name="core.ping")
def ping():
    """Used by the system check to prove the background worker is running."""
    return "pong"
