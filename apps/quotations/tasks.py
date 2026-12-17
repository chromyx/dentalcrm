from celery import shared_task

from apps.core.subscription import while_active


@shared_task(name="quotations.expire")
@while_active
def expire_preventivs():
    """Nightly: sent preventivs past their validity date become Expired."""
    from apps.core import modules

    from .services import expire_overdue

    if not modules.on("preventiva"):  # P2c: kept as they are while Preventiva is off; expire again once it is back
        return 0
    return expire_overdue()


@shared_task(name="quotations.purge_deleted")
@while_active
def purge_deleted():
    """Every 15 minutes: deleted preventivi older than 6 hours are removed for good."""
    from .services import purge_deleted

    return purge_deleted()
