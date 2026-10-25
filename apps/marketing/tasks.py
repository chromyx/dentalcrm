from celery import shared_task


@shared_task(name="marketing.sync_leads")
def sync_leads():
    """Every 15 minutes: new leads from Meta. Does nothing until Meta is connected."""
    from .services import sync_leads as run

    result = run()
    return result.count if result else 0


@shared_task(name="marketing.sync_spend")
def sync_spend():
    """Every morning: ad spend per campaign for the last week."""
    from .services import sync_spend as run

    result = run()
    return result.count if result else 0
