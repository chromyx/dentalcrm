from celery import shared_task

from apps.core.subscription import while_active


@shared_task(name="gcal.sync")
@while_active
def sync():
    """Every 5 minutes: the Google calendar follows the CRM. Does nothing until Google is connected."""
    from .google import GoogleError
    from .services import sync as run

    try:
        return run() or 0
    except GoogleError:
        return 0  # the problem is saved on the connection and shown in Settings and on Today
