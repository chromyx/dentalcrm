from celery import shared_task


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
