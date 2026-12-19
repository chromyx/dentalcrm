"""Remote clinic status and billing. The platform runs on a dedicated installation."""

import hmac
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

TIMEOUT = 8  # seconds per clinic; the page waits for the slowest one


# ---- every copy -------------------------------------------------------------------------------------------------

def paid_until():
    """The date this copy is paid until: the one set from the control page, else PAID_UNTIL, else None."""
    from .models import Subscription

    stored = Subscription.objects.filter(pk=1).values_list("paid_until", flat=True).first()
    return stored or getattr(settings, "PAID_UNTIL", None)


KEEP = object()  # "leave this date as it is"


def trial_until():
    """P2f: the end of this copy's free trial, set from the platform, or None."""
    from .models import Subscription

    return Subscription.objects.filter(pk=1).values_list("trial_until", flat=True).first()


def pilot():
    """(free pilot?, its review date) as set from the platform."""
    from .models import Subscription

    return Subscription.objects.filter(pk=1).values_list("free_pilot", "pilot_review_on").first() or (False, None)


def set_paid_until(value, trial=KEEP, pilot=KEEP):
    """Store the date (a date or None = back to PAID_UNTIL), the trial end and the free pilot (free?, review date) when
    given, all at once. Recorded in the History of changes as "system"."""
    from .models import Subscription

    with transaction.atomic():
        row = Subscription.objects.select_for_update().filter(pk=1).first() or Subscription()
        if value is not KEEP:
            row.paid_until = value
        if trial is not KEEP:
            row.trial_until = trial
        if pilot is not KEEP:
            row.free_pilot, row.pilot_review_on = pilot
        row.save()
    return paid_until()


def installation_id():
    """S1: this installation's id, reported to the platform, which confirms it once. Derived one-way from the copy's
    own SECRET_KEY, so reading the status writes nothing; a restore with the same settings is the same installation,
    another copy (even with the same control key) answers with another id."""
    from django.utils.crypto import salted_hmac

    return salted_hmac("kartela.installation", "id").hexdigest()[:32]


def authorised(header):
    key = settings.KARTELA_CONTROL_KEY
    if not key or not header or not header.startswith("Bearer "):
        return False
    return hmac.compare_digest(header[7:].strip().encode(), key.encode())


def worker_seen():
    from django.core.cache import cache
    from redis.exceptions import RedisError

    try:
        return cache.get(f"worker-heartbeat:{installation_id()}")
    except RedisError:
        return None


def _age(moment, now):
    """Whole seconds since an ISO time, or None."""
    try:
        return max(0, int((now - datetime.fromisoformat(moment)).total_seconds()))
    except (TypeError, ValueError):
        return None


HEALTH = {"version": str, "worker_age_seconds": int, "last_backup": str, "last_restore_test": str,
          "last_restore_ok": bool, "failed_backups_7d": int}


def health(status):
    """A2: the health facts of one answer, checked, as the panel stores them (a missing or odd one is None)."""
    return {key: status.get(key) if type(status.get(key)) is kind else None for key, kind in HEALTH.items()}


def health_view(facts):
    """The stored facts for the page: times as datetimes, the worker's age in minutes."""
    def when(value):
        try:
            return datetime.fromisoformat(value) if value else None
        except (TypeError, ValueError):
            return None

    age = facts.get("worker_age_seconds")
    return {**facts, "backup_at": when(facts.get("last_backup")), "restore_at": when(facts.get("last_restore_test")),
            "worker_minutes": age // 60 if type(age) is int else None}


def owner_reference(username, key):
    """Match the designated owner across installations without sending login names."""
    return hmac.new(key.encode(), f"owner:{username}".encode(), "sha256").hexdigest()


def copy_status(today=None):
    """What the control page shows about this copy. No patient data: counts, dates and connection results only."""
    from django.contrib.auth import get_user_model

    from .models import ClinicSettings, Feedback
    from . import modules, support
    from .plans import held
    from .services.pilot import operational_counts, weekly_usage
    from .services.system_check import check_connections
    from .subscription import state as billing_state, status

    from apps.backups.models import BackupRun, RestoreTest

    restore = RestoreTest.objects.exclude(finished_at=None).order_by("-finished_at").values_list(
        "finished_at", "status").first()
    seen = worker_seen()
    backup = BackupRun.objects.filter(status=BackupRun.Status.OK, finished_at__isnull=False).order_by(
        "-finished_at").values_list("finished_at", flat=True).first()
    state, state_date = status(today)
    paid = paid_until()
    users = (get_user_model().objects.filter(is_active=True).exclude(last_login=None).exclude(username=support.USERNAME)
             .order_by("-last_login"))
    last = users.first()
    owners = users.filter(is_superuser=True).values_list("username", "last_login")
    package = held()  # the package received (P2b), else the one in the settings
    now = timezone.now()
    return {
        "clinic": ClinicSettings.get().name,
        "version": os.environ.get("SOURCE_COMMIT", "")[:7],  # Coolify sets SOURCE_COMMIT on each deploy
        "paid_until": paid.isoformat() if paid else None,
        "trial_until": trial.isoformat() if (trial := trial_until()) else None,
        "free_pilot": pilot()[0],
        "pilot_review_on": review.isoformat() if (review := pilot()[1]) else None,
        "billing_state": billing_state(today)[0],  # pilot | trial | paid | due | grace | paused | open (no date: never paused)
        "active_features": sorted(modules.enabled().intersection(modules.SWITCHES)),
        "plan": package["plan"],
        "config_version": package["config_version"],
        "module_overrides": package["module_overrides"],
        "package_enforced": False,  # not fully: P2c blocks pages, menu, tabs and jobs; gaps in docs/kartela/DOREZIMI.md
        "enforcement": "partial",
        "last_backup": backup.isoformat() if backup else None,
        "billing": state,
        "billing_date": state_date.isoformat() if state_date else None,
        "checks": [{"name": c.name, "ok": c.ok} for c in check_connections()],
        "worker_seen": seen,
        # A2 (ID10) health facts, nothing about patients
        "worker_age_seconds": _age(seen, now),
        "last_restore_test": restore[0].isoformat() if restore else None,
        "last_restore_ok": restore[1] == RestoreTest.Status.OK if restore else None,
        "failed_backups_7d": BackupRun.objects.filter(status=BackupRun.Status.FAILED,
                                                      started_at__gte=now - timedelta(days=7)).count(),
        "weeks": [{**w, "week": w["week"].isoformat()} for w in weekly_usage(weeks=4, today=today)],
        "operations": operational_counts(now),
        "last_login": last.last_login.isoformat() if last else None,
        "open_notes": Feedback.objects.filter(done_at=None).count(),
        "support": support.minutes(now),  # A1: {visit id: minutes} of Kartela's support visits
        # S1: who answers (installation), when (an old or replayed answer is refused) and whether an owner logged in
        "installation_id": installation_id(),
        "now": now.isoformat(),
        "owner_logins": {owner_reference(name, settings.KARTELA_CONTROL_KEY): login.isoformat()
                         for name, login in owners} if settings.KARTELA_CONTROL_KEY else {},
    }


# ---- the operator's copy: the control page ----------------------------------------------------------------------

class ControlError(Exception):
    pass


def _call(clinic, path, data=None):
    from .secrets import decrypt

    if data is not None and clinic.installation_id:
        # Older copies also report their identity. New copies check it again when they receive the change.
        current = _call(clinic, "/kartela/status/")
        if not isinstance(current, dict) or current.get("installation_id") != clinic.installation_id:
            raise ControlError("Clinic installation does not match the confirmed copy")
        data = {**data, "expected_installation": clinic.installation_id}
    url = clinic.url.rstrip("/") + path
    body = urllib.parse.urlencode(data).encode() if data is not None else None
    request = urllib.request.Request(url, data=body, method="POST" if data is not None else "GET", headers={
        "Accept": "application/json", "User-Agent": "Kartela-control"})
    request.add_unredirected_header("Authorization", f"Bearer {decrypt(clinic.token_encrypted)}")
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            return json.loads(response.read().decode())
    except urllib.error.HTTPError as exc:
        reason = {404: "wrong key or address", 400: "the copy refused it as invalid",
                  409: "the copy holds a newer or different package",
                  412: "clinic installation changed"}.get(exc.code, f"HTTP {exc.code}")
        raise ControlError(reason) from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise ControlError(f"no answer ({getattr(exc, 'reason', exc)})") from exc
    except ValueError as exc:
        raise ControlError("not a Kartela copy (no JSON)") from exc


def fetch(clinic):
    """One clinic's status, or {"error": ...}."""
    from .secrets import decrypt

    try:
        result = decorate(_call(clinic, "/kartela/status/"))
        owners = result.pop("owner_logins", {})
        key = decrypt(clinic.token_encrypted)
        if not (key and isinstance(owners, dict)):
            result["owner_login"] = None
        elif clinic.admin_username:
            result["owner_login"] = owners.get(owner_reference(clinic.admin_username, key))
        else:  # added before the owner's name was asked (DREAM): any Owner of that copy counts
            # one copy's ISO times share one offset, so the latest is the largest string
            result["owner_login"] = max((v for v in owners.values() if isinstance(v, str)), default=None)
        result["applied"] = bool(clinic.plan and clinic.config_version
                                 and result.get("plan") == clinic.plan
                                 and result.get("config_version") == clinic.config_version
                                 and result.get("module_overrides", {}) == clinic.module_overrides)
        return result
    except ControlError as exc:
        return {"error": str(exc)}
    except (TypeError, AttributeError, KeyError, ValueError):
        return {"error": "Invalid clinic status"}


def decorate(status):
    """What the page shows worked out: the last 4 weeks added up, the names of red connections, dates as dates."""
    weeks = status.get("weeks") or []
    fields = ("patients", "visits", "receipts", "payments", "logins")
    def counts(row, keys):
        return isinstance(row, dict) and all(type(row.get(k)) is int and row[k] >= 0 for k in keys)

    status["totals"] = ({k: sum(w[k] for w in weeks) for k in fields}
                        if isinstance(weeks, list) and len(weeks) == 4 and all(counts(w, fields) for w in weeks) else None)
    operations = status.get("operations")
    keys = ("appointments_next_7d", "doctor_requests", "scan_reviews", "message_problems")
    status["operations"] = {k: operations[k] for k in keys} if counts(operations, keys) else None
    checks = status.get("checks") or []
    from .clinic_setup import REQUIRED_CHECKS
    status["checks_complete"] = (isinstance(checks, list)
                                 and all(isinstance(c, dict) and isinstance(c.get("name"), str)
                                         and type(c.get("ok")) is bool for c in checks)
                                 and REQUIRED_CHECKS <= {c["name"] for c in checks})
    status["red"] = [c["name"] for c in checks if isinstance(c, dict) and c.get("ok") is False and "name" in c]
    for key in ("paid_until", "billing_date", "trial_until", "pilot_review_on"):
        if key in status:  # S1: a missing field stays missing (not read as an explicit "none")
            status[key] = date.fromisoformat(status[key]) if status[key] else None
    if status.get("last_login"):
        status["last_login"] = datetime.fromisoformat(status["last_login"])
    try:  # for the page only: readiness() reads the text of last_backup itself
        status["backup_at"] = datetime.fromisoformat(status["last_backup"]) if status.get("last_backup") else None
    except (TypeError, ValueError):
        status["backup_at"] = None
    return status


def overview():
    """[(clinic, status)] for every clinic on the control page, asked all at once."""
    from .models import ManagedClinic

    clinics = list(ManagedClinic.objects.filter(archived_at=None))
    if not clinics:
        return []
    with ThreadPoolExecutor(max_workers=min(8, len(clinics))) as pool:
        return list(zip(clinics, pool.map(fetch, clinics)))


def push_paid_until(clinic, value):
    """Set a clinic's paid-until date (a date, or None to clear it). Returns the date the clinic now reports."""
    answer = _call(clinic, "/kartela/paid-until/", {"paid_until": value.isoformat() if value else ""})
    return date.fromisoformat(answer["paid_until"]) if answer.get("paid_until") else None


def push_trial(clinic, value):
    """P2f: set a clinic's trial end (a date, or None to end it), leaving its paid-until date alone. Returns the trial
    end the clinic now reports; ControlError when it does not answer."""
    answer = _call(clinic, "/kartela/paid-until/", {"trial_until": value.isoformat() if value else ""})
    try:
        return date.fromisoformat(answer["trial_until"]) if answer.get("trial_until") else None
    except (TypeError, ValueError) as exc:
        raise ControlError("the copy answered without a trial date") from exc


def push_pilot(clinic, free, review, **also):
    """Set a clinic's free pilot and review date (with `also`: its paid-until and trial dates in the same step, None
    clears one). ControlError unless the copy repeats exactly what was sent; an older copy that does not know pilots
    refuses or answers without."""
    sent = {"free_pilot": free, "pilot_review_on": review.isoformat() if review else None,
            **{k: v.isoformat() if v else None for k, v in also.items()}}
    answer = _call(clinic, "/kartela/paid-until/", {**{k: v or "" for k, v in sent.items()}, "free_pilot": "1" if free else "0"})
    if not isinstance(answer, dict) or any(answer.get(k, "missing") != v for k, v in sent.items()):
        raise ControlError("the copy did not confirm the pilot")


def push_package(clinic, package):
    """P2b: send a package to the clinic's copy. Returns its answer (checked by plans.acknowledges)."""
    price = package["monthly_price_eur"]
    return _call(clinic, "/kartela/package/", {
        "plan": package["plan"], "config_version": package["config_version"],
        "module_overrides": json.dumps(package["module_overrides"], sort_keys=True),
        "monthly_price_eur": "" if price is None else str(price)})


def add_clinic(name, url, key, plan=""):
    from .models import ManagedClinic
    from .secrets import encrypt

    return ManagedClinic.objects.create(name=name.strip(), url=url.strip().rstrip("/"), token_encrypted=encrypt(key.strip()),
                                        plan=plan, config_version=1 if plan else 0)


def archive_clinic(clinic):
    clinic.archived_at = timezone.now()
    clinic.installation_id = ""
    clinic.identity_confirmed_at = None
    clinic.save(update_fields=["archived_at", "installation_id", "identity_confirmed_at"])


def is_operator(user):
    return (settings.KARTELA_OPERATOR and user.is_authenticated and user.is_active
            and user.pk == settings.KARTELA_OPERATOR_ID and not user.is_staff and not user.is_superuser)


class PlatformBoundary:
    """On the platform installation serve only authentication and inventory, even for administrators."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_view(self, request, view, args, kwargs):
        from django.http import Http404
        from django.shortcuts import redirect

        if not settings.KARTELA_OPERATOR_ID:
            return
        name = request.resolver_match.view_name
        if name in {"accounts:login", "accounts:logout", "set_language", "core:health", "accounts:password_reset",
                    "accounts:password_reset_done", "accounts:password_reset_confirm", "accounts:password_reset_complete",
                    "accounts:email_confirm"}:
            return
        if not is_operator(request.user):
            raise Http404
        if name in {"core:home", "clinic:home"} and request.method == "GET":
            return redirect("core:clinics")
        if name not in {"core:clinics", "core:clinic_archive", "core:clinic_billing", "core:clinic_package",
                        "core:clinic_package_sync", "core:clinic_new", "core:clinic_steps",
                        "core:clinic_provisioned", "core:clinic_identity", "core:clinic_support",
                        "accounts:password_change", "accounts:password_change_done", "accounts:email_verify"}:
            raise Http404
