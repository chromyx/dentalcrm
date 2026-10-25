"""Checks that every part of the system is reachable: database, Redis, background worker, PDF engine."""

from dataclasses import dataclass

from django.conf import settings
from django.db import connection


@dataclass
class CheckResult:
    name: str
    ok: bool
    detail: str


def check_database() -> CheckResult:
    try:
        connection.ensure_connection()
        version = ".".join(str(part) for part in connection.get_database_version())
        return CheckResult("Database", True, f"{connection.display_name} {version}")
    except Exception as exc:  # noqa: BLE001 - any failure means "not reachable"
        return CheckResult("Database", False, exc.__class__.__name__)


def check_redis() -> CheckResult:
    import redis

    try:
        client = redis.Redis.from_url(settings.CELERY_BROKER_URL, socket_connect_timeout=2)
        client.ping()
        return CheckResult("Redis (job queue)", True, "reachable")
    except Exception as exc:  # noqa: BLE001
        return CheckResult("Redis (job queue)", False, exc.__class__.__name__)


def check_worker(timeout: float = 3.0) -> CheckResult:
    from .. import tasks

    if getattr(settings, "CELERY_TASK_ALWAYS_EAGER", False):
        return CheckResult("Background worker", tasks.ping.delay().get() == "pong", "eager mode (tests)")
    try:
        reply = tasks.ping.delay().get(timeout=timeout)
        return CheckResult("Background worker", reply == "pong", "answered")
    except Exception as exc:  # noqa: BLE001
        return CheckResult("Background worker", False, f"no answer ({exc.__class__.__name__})")


def render_test_pdf() -> bytes:
    """A one-page PDF with Italian accents and currency symbols, to verify fonts and the PDF engine."""
    from weasyprint import HTML

    html = """
    <html><head><style>
      @page { size: A4; margin: 2cm; }
      body { font-family: 'DejaVu Sans', sans-serif; }
      h1 { color: #0f766e; }
      td { padding: 4px 12px 4px 0; }
    </style></head><body>
      <h1>DREAM DENTAL CLINIC</h1>
      <p>PDF engine test · Prova del motore PDF</p>
      <table>
        <tr><td>Accenti</td><td>àèéìòù ÀÈÉÌÒÙ</td></tr>
        <tr><td>Albanian</td><td>ë ç Ë Ç</td></tr>
        <tr><td>EUR</td><td>€ 2.707,50</td></tr>
        <tr><td>ALL</td><td>ALL 270.750</td></tr>
      </table>
    </body></html>
    """
    return HTML(string=html).write_pdf()


def check_pdf() -> CheckResult:
    try:
        pdf = render_test_pdf()
        return CheckResult("PDF engine", pdf.startswith(b"%PDF"), f"{len(pdf):,} bytes")
    except Exception as exc:  # noqa: BLE001
        return CheckResult("PDF engine", False, exc.__class__.__name__)


def run_all() -> list[CheckResult]:
    return [check_database(), check_redis(), check_worker(), check_pdf()]
