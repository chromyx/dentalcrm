"""A1 · Kartela support entry (owner, 2026-12-16: "Bergi needs direct admin support access when troubleshooting a
selected clinic. No extra owner approval for each incident. Record support access.").

On the operator's panel, "Support" on a clinic's card asks that clinic's copy (control key, confirmed installation) for a
one-use link that works for LINK; only its hash is kept. The operator's browser opens it and is logged in on that copy
as the support user (Admin, never Owner) for at most LENGTH, with a "Leave support" bar on every page. The start and
the end are in the clinic's own History; the panel keeps each visit with the minutes the copy reports."""

import hashlib
import secrets
from datetime import timedelta

from django.contrib.auth import get_user_model, logout
from django.db import transaction
from django.shortcuts import redirect
from django.utils import timezone

from apps.audit import recorder

LINK = timedelta(minutes=2)
LENGTH = timedelta(minutes=60)
USERNAME = "kartela-support"
SESSION_KEY = "kartela_support"


def _hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


# ---- the clinic's copy ------------------------------------------------------------------------------------------

def support_user():
    """The one support account, made on first use with no password. Always Admin: never Owner, even if changed."""
    user = get_user_model().objects.filter(username=USERNAME).first()
    if user is None:
        user = get_user_model()(username=USERNAME, first_name="Kartela", last_name="support")
        user.set_unusable_password()
    if user.pk is None or not user.is_staff or user.is_superuser:
        user.is_staff, user.is_superuser = True, False
        with recorder.system():
            user.save()
    return user


def make_link():
    """(visit, token) for a new one-use link. An unused link is nobody's access: only its use goes in the History."""
    from .models import SupportVisit

    close_expired()
    token = secrets.token_urlsafe(32)
    with recorder.system():
        visit = SupportVisit.objects.create(token_hash=_hash(token), link_until=timezone.now() + LINK)
    return visit, token


@transaction.atomic
def enter(token, user, now=None):
    """Start the visit this link opens, recorded as the support user; None when the link is unknown, used or late."""
    from .models import SupportVisit

    now = now or timezone.now()
    visit = SupportVisit.objects.select_for_update().filter(token_hash=_hash(token)).first()
    if visit is None or visit.started_at or visit.link_until < now or not user.is_active:
        return None
    mark = recorder.set_current_user(user)
    try:
        visit.started_at, visit.ends_at = now, now + LENGTH
        visit.save(update_fields=["started_at", "ends_at"])
    finally:
        recorder.reset_current_user(mark)
    return visit


def _end(visit, now):
    if visit.ended_at is None:
        visit.ended_at = min(now, visit.ends_at)
        visit.save(update_fields=["ended_at"])


def close_expired(now=None):
    """Visits whose hour ran out with nobody pressing Leave: their end goes in the History as "system"."""
    from .models import SupportVisit

    now = now or timezone.now()
    for visit in SupportVisit.objects.filter(ended_at=None, ends_at__lte=now):
        _end(visit, now)


def leave(request):
    """End this browser's support visit (in the History as the support user) and log it out."""
    from .models import SupportVisit

    visit = SupportVisit.objects.filter(pk=request.session.get(SESSION_KEY)).first()
    if visit:
        _end(visit, timezone.now())
    logout(request)


def minutes(now=None):
    """{visit id: minutes} of the last 90 days, for the panel (counts only, nothing about patients)."""
    from .models import SupportVisit

    since = (now or timezone.now()) - timedelta(days=90)
    return {str(v.pk): v.minutes for v in SupportVisit.objects.filter(started_at__gte=since)}


class SupportMiddleware:
    """The support user stays logged in only inside an open visit of this browser, LENGTH at most. Placed after the
    audit middleware, so its end is recorded as the support user."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated and user.get_username() == USERNAME:
            from .models import SupportVisit

            visit = SupportVisit.objects.filter(pk=request.session.get(SESSION_KEY), ended_at=None).first()
            if visit is None or visit.ends_at <= timezone.now():
                leave(request)
                return redirect("accounts:login")
            request.support_until = visit.ends_at
        return self.get_response(request)


# ---- the operator's panel ---------------------------------------------------------------------------------------

def start(clinic):
    """Ask the clinic's copy for a support link; record the visit here and return the address to open."""
    from .control import ControlError, _call
    from .models import SupportSession

    answer = _call(clinic, "/kartela/support/", {})
    answer = answer if isinstance(answer, dict) else {}
    path, visit = answer.get("path"), answer.get("visit")
    if not (isinstance(path, str) and path.startswith("/kartela/support/") and type(visit) is int):
        raise ControlError("the copy did not give a support link")
    SupportSession.objects.get_or_create(clinic=clinic, visit=visit)
    return clinic.url.rstrip("/") + path


def note_minutes(clinic, reported):
    """Store the minutes the clinic's copy reported for its visits (only rows that changed)."""
    from .models import SupportSession

    if not isinstance(reported, dict):
        return
    for session in SupportSession.objects.filter(clinic=clinic, visit__in=[int(k) for k in reported if k.isdigit()]):
        value = reported.get(str(session.visit))
        if type(value) is int and value >= 0 and value != session.minutes:
            session.minutes = value
            session.save(update_fields=["minutes"])


def totals():
    """{clinic id: {"minutes", "visits"}} from the panel's own records: known even while a copy does not answer."""
    from django.db.models import Count, Sum

    from .models import SupportSession

    return {r["clinic"]: r for r in SupportSession.objects.exclude(minutes=None).values("clinic")
            .annotate(minutes=Sum("minutes"), visits=Count("pk"))}
