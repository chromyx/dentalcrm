from celery import shared_task


@shared_task(name="quotations.expire")
def expire_preventivs():
    """Nightly: sent preventivs past their validity date become Expired."""
    from .services import expire_overdue

    return expire_overdue()
