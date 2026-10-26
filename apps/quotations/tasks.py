from celery import shared_task


@shared_task(name="quotations.expire")
def expire_preventivs():
    """Nightly: sent preventivs past their validity date become Expired."""
    from .services import expire_overdue

    return expire_overdue()


@shared_task(name="quotations.purge_deleted")
def purge_deleted():
    """Every 15 minutes: deleted preventivi older than 6 hours are removed for good."""
    from .services import purge_deleted

    return purge_deleted()
