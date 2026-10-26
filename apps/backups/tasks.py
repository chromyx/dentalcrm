from celery import shared_task


@shared_task(name="backups.daily")
def backup_daily():
    from .service import run_backup

    return run_backup("daily").status


@shared_task(name="backups.monthly")
def backup_monthly():
    from .service import run_backup

    return run_backup("monthly").status


@shared_task(name="backups.manual")
def backup_manual():
    from .service import run_backup

    return run_backup("manual").status


@shared_task(name="backups.restore_test")
def restore_test():
    from .service import restore_test as run_test

    return run_test().status
