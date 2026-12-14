from celery import shared_task

from apps.core.subscription import while_active


@while_active
def _meta_on():
    """P2c: Meta jobs run only while Meta is in the plan (Meta needs Leads). Off = nothing fetched, nothing changed."""
    from apps.core import modules

    return modules.on("meta")


@shared_task(name="marketing.sync_leads")
def sync_leads():
    """Every 2 minutes: new leads from Meta, so they are in the CRM about as soon as the phone rings.
    Does nothing until Meta is connected. Quiet runs (nothing new, no error) are only kept for a day."""
    from datetime import timedelta

    from django.utils import timezone

    from .models import SyncRun
    from .services import sync_leads as run

    if not _meta_on():
        return 0
    result = run()
    SyncRun.objects.filter(kind=SyncRun.Kind.LEADS, ok=True, count=0, finished_at__lt=timezone.now() - timedelta(days=1)).delete()
    return result.count if result else 0


@shared_task(name="marketing.sync_spend")
def sync_spend():
    """Every morning: ad spend per campaign for the last week."""
    from .services import sync_spend as run

    if not _meta_on():
        return 0
    result = run()
    return result.count if result else 0


@shared_task(name="marketing.import_everything")
def import_everything():
    """Started from Settings → Meta: every lead Meta still has, from every page and form."""
    from .services import import_everything as run

    if not _meta_on():
        return 0
    result = run()
    return result.count if result else 0
