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
      <h1>Kartela</h1>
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


def _age(when):
    from django.utils import timezone
    from django.utils.timesince import timesince

    return timesince(when, timezone.now()) if when else ""


def check_connections() -> list[CheckResult]:
    """2.2 (E1): the last result of every connection the clinic uses, read from what each job already records.
    Connections that are not set up are left out."""
    from datetime import timedelta

    from django.utils import timezone

    from apps.backups.models import BackupRun, RestoreTest
    from apps.clinic.models import LabMailbox, WhatsAppSettings
    from apps.gcal.models import GoogleConnection
    from apps.marketing.models import MetaConnection

    now = timezone.now()
    results = []
    backup = BackupRun.objects.filter(status=BackupRun.Status.OK).order_by("-finished_at").first()
    failed = BackupRun.objects.filter(status=BackupRun.Status.FAILED).order_by("-started_at").first()
    fresh = backup and backup.finished_at and backup.finished_at > now - timedelta(hours=36)
    detail = f"last OK {_age(backup.finished_at)} ago" if backup else "no backup yet"
    if failed and (not backup or failed.started_at > backup.finished_at):
        detail += f"; last try failed: {failed.error[:150]}"
    results.append(CheckResult("Backups", bool(fresh), detail))
    test = RestoreTest.objects.order_by("-started_at").first()
    results.append(CheckResult("Restore test", bool(test and test.status == RestoreTest.Status.OK
                                                     and test.started_at > now - timedelta(days=8)),
                               f"{test.get_status_display()} {_age(test.started_at)} ago {test.error[:150]}" if test else "never run"))

    def stored(name, conn, last_ok, on):
        if not on:
            return
        broken = bool(conn.last_error) and (not last_ok or (getattr(conn, "last_error_at", None) or now) >= last_ok)
        results.append(CheckResult(name, not broken, conn.last_error[:200] if broken else (
            f"last OK {_age(last_ok)} ago" if last_ok else "set up")))

    from apps.core import modules

    meta = MetaConnection.objects.filter(pk=1).first()
    if meta and modules.on("meta"):  # P2c: a module off in the plan is not checked or alerted on
        stored("Meta", meta, meta.last_leads_sync, meta.active and bool(meta.token_encrypted))
    google = GoogleConnection.objects.filter(pk=1).first()
    if google:
        stored("Google Calendar", google, google.last_sync, google.active and bool(google.refresh_token_encrypted))
    whatsapp = WhatsAppSettings.objects.filter(pk=1).first()
    if whatsapp:
        stored("WhatsApp", whatsapp, None, whatsapp.ready)
    lab = LabMailbox.objects.filter(pk=1).first()
    if lab and modules.on("lab_mail"):  # A3: switched off by the clinic, not checked or alerted on
        stored("Lab mailbox", lab, lab.last_checked, lab.ready)
    return results


def alert_owner():
    """The daily job: e-mail the Owner(s) once a day when a check is red. Safe to run twice (one e-mail a day)."""
    from django.contrib.auth import get_user_model
    from django.core.cache import cache
    from django.core.mail import send_mail
    from django.utils import timezone

    from apps.core.models import ClinicSettings

    # No worker ping: this job runs on the worker (so it answers), and Celery forbids waiting on a task inside one.
    checks = [check_database(), check_redis(), check_pdf()] + check_connections()
    bad = [r for r in checks if not r.ok]
    if not bad or not cache.add(f"health-mail-{timezone.localdate()}", 1, 60 * 60 * 26):
        return 0
    owners = list(get_user_model().objects.filter(is_superuser=True, is_active=True).exclude(email="")
                  .values_list("email", flat=True))
    if not owners:
        return 0
    clinic = ClinicSettings.get().name
    lines = "\n".join(f"- {r.name}: {r.detail}" for r in bad)
    send_mail(f"{clinic}: something is not working",
              f"Clinic: {clinic}\n\nThese checks are red:\n{lines}\n\nSettings → System check shows them all.",
              None, owners)
    return len(bad)
