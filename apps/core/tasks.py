from celery import shared_task


@shared_task(name="core.worker_heartbeat")
def worker_heartbeat():
    """Prove the scheduler, worker, clinic database and shared cache worked together recently."""
    from django.core.cache import cache
    from django.db import connection
    from django.utils import timezone

    from .control import installation_id

    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
    cache.set(f"worker-heartbeat:{installation_id()}", timezone.now().isoformat(), timeout=300)
    from .support import close_expired

    close_expired()  # A1: a support visit whose hour ran out gets its end in the History within 2 minutes


@shared_task(name="core.ping")
def ping():
    """Used by the system check to prove the background worker is running."""
    return "pong"


@shared_task(name="core.exchange_rate")
def exchange_rate():
    """Working days, early afternoon and evening: the Bank of Albania's official EUR→ALL rate (apps/core/exchange.py)."""
    from .exchange import update

    row = update()
    return str(row) if row else "unchanged"


@shared_task(name="core.health_alert")
def health_alert():
    """2.2: e-mail the Owner when a check on Settings → System check is red (once a day)."""
    from .services.system_check import alert_owner

    return alert_owner()


@shared_task(name="core.package_retry")
def package_retry():
    """P2f, platform only: send each package and trial date a clinic has not confirmed yet (waits longer after each
    failure; a clinic never receives the same version twice). Does nothing on a clinic's own copy."""
    from .plans import retry_pending

    return retry_pending()


@shared_task(name="core.demo_reset")
def demo_reset():
    """3.4: the demo copy starts each day clean (only scheduled when DEMO_SITE=true)."""
    from django.core.management import call_command

    call_command("load_local_demo", "--reset")


@shared_task(name="core.send_feedback", autoretry_for=(OSError,), retry_backoff=60, max_retries=3)
def send_feedback(pk):
    """4.1: e-mail a note to Kartela's developer (once; retried when the mail server does not answer)."""
    from .services.pilot import send_feedback as send

    return send(pk)
