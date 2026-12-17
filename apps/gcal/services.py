"""Connecting to Google, and making the clinic's Google Calendar match the CRM."""

import hashlib
import json
from datetime import timedelta

from django.conf import settings
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.core import secrets

from . import google
from .models import GoogleConnection, GoogleEvent

CALENDAR_NAME = "Kartela"
PAST_DAYS, FUTURE_DAYS = 30, 365


# ---------- Connection ----------

def save_client(client_id, client_secret):
    conn = GoogleConnection.get()
    conn.client_id = client_id.strip()
    if client_secret.strip():
        conn.client_secret_encrypted = secrets.encrypt(client_secret.strip())
    conn.save()
    return conn


def finish_connect(code, redirect_uri):
    """After the Google login: keep the long-lasting key (encrypted) and find or create the clinic's calendar."""
    conn = GoogleConnection.get()
    tokens = google.exchange_code(conn.client_id, conn.client_secret, code, redirect_uri)
    if not tokens.get("refresh_token"):
        raise google.GoogleError(_("Google did not give a lasting key. Remove the CRM's access in your Google account "
                                   "(Security → Third-party access) and connect again."))
    conn.refresh_token_encrypted = secrets.encrypt(tokens["refresh_token"])
    token = tokens["access_token"]
    try:
        conn.account_email = google.request("GET", "https://www.googleapis.com/oauth2/v2/userinfo", token).get("email", "")
    except google.GoogleError:
        conn.account_email = ""
    calendars = google.request("GET", f"{google.API}/users/me/calendarList", token).get("items", [])
    found = next((c for c in calendars if c.get("summary") == CALENDAR_NAME), None)
    if found is None:
        found = next((c for c in calendars if c.get("summary") == "Dream Dental CRM"), None)
    if found is None:
        found = google.request("POST", f"{google.API}/calendars", token,
                               body={"summary": CALENDAR_NAME, "timeZone": settings.TIME_ZONE})
    conn.calendar_id, conn.calendar_name = found["id"], found.get("summary", CALENDAR_NAME)
    conn.last_error = ""
    conn.save()
    return conn


def disconnect():
    conn = GoogleConnection.get()
    conn.refresh_token_encrypted, conn.calendar_id, conn.calendar_name, conn.account_email = "", "", "", ""
    conn.save()
    GoogleEvent.objects.all().delete()


# ---------- What the calendar should show ----------

def _name(person, conn):
    if conn.names == GoogleConnection.Names.FULL:
        return person.display_name
    letters = [p[0] for p in (person.first_name, person.last_name) if p]
    return ".".join(letters).upper() + "." if letters else (person.display_name[:2] + ".")


def _timed(start, minutes):
    return {"start": {"dateTime": timezone.localtime(start).isoformat(), "timeZone": settings.TIME_ZONE},
            "end": {"dateTime": timezone.localtime(start + timedelta(minutes=minutes)).isoformat(), "timeZone": settings.TIME_ZONE}}


def desired_events(conn, today=None, travel=None):
    """{key: event body} for everything from 30 days ago to a year ahead. No phone numbers, notes or prices.
    travel: include flights and pickups (None = only while Travel is in the plan)."""
    from apps.finance.models import Expense
    from apps.people.models import FollowUp
    from apps.visits.models import Appointment, Visit

    today = today or timezone.localdate()
    first, last = today - timedelta(days=PAST_DAYS), today + timedelta(days=FUTURE_DAYS)
    full = conn.names == GoogleConnection.Names.FULL
    events = {}
    for v in Visit.objects.filter(date__isnull=False, date__lte=last).exclude(end_date__lt=first).select_related("person"):
        if (v.end_date or v.date) < first:
            continue
        events[f"visit:{v.pk}"] = {
            "summary": f"🦷 {_name(v.person, conn)} · {v.label} ({v.get_status_display().lower()})",
            "start": {"date": v.date.isoformat()}, "end": {"date": ((v.end_date or v.date) + timedelta(days=1)).isoformat()},
            "transparency": "transparent",
        }
    for a in (Appointment.objects.exclude(status="cancelled").filter(starts_at__date__gte=first, starts_at__date__lte=last)
              .select_related("visit__person")):
        prefix = "✗ " if a.status == "no_show" else ""
        events[f"appointment:{a.pk}"] = {"summary": f"{prefix}{_name(a.visit.person, conn)} · {a.what or _('Appointment')}",
                                         "description": str(a.visit.label), **_timed(a.starts_at, a.duration_minutes)}
    for f in (FollowUp.objects.filter(status="open", time__isnull=False, kind__in=["call", "video"],
                                      due_on__gte=first, due_on__lte=last).select_related("person")):
        start = timezone.make_aware(timezone.datetime.combine(f.due_on, f.time))
        icon = "🎥" if f.kind == "video" else "📞"
        events[f"call:{f.pk}"] = {"summary": f"{icon} {f.get_kind_display()} · {_name(f.person, conn)}",
                                  "description": f.reason if full else "", **_timed(start, 30)}
    from apps.core import modules

    # P2c/P2f: new flights and pickups only while Travel is in the plan; sync() keeps the ones already in Google
    # (owner, 2026-12-13); on again = the same keys, so nothing is doubled.
    trips = Expense.objects.exclude(status="cancelled").filter(category__in=["flight", "transfer"])
    for e in (trips if (modules.on("travel") if travel is None else travel) else trips.none()).select_related("person"):
        moment = e.ends_at if (e.category == "flight" and e.direction == "arrival") else e.starts_at
        if moment is None or not (first <= timezone.localtime(moment).date() <= last):
            continue
        what = _("lands") if e.direction == "arrival" else (_("pickup") if e.category == "transfer" else _("flies home"))
        events[f"travel:{e.pk}"] = {"summary": f"{'🚐' if e.category == 'transfer' else '✈'} {_name(e.person, conn)} {what}",
                                    "description": " · ".join(x for x in (e.route, e.reference) if x), **_timed(moment, 30)}
    for key, body in events.items():
        body["extendedProperties"] = {"private": {"crm": key}}
    return events


def _fingerprint(body):
    return hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


# ---------- Sync ----------

def sync():
    """Make the Google calendar match the CRM: add new, change changed, remove what's gone. Returns the number
    of changes, or None when not connected. Safe to run as often as wanted."""
    conn = GoogleConnection.get()
    if not (conn.is_connected and conn.active):
        return None
    try:
        token = google.access_token(conn.client_id, conn.client_secret, conn.refresh_token)
        wanted = desired_events(conn)
        known = {e.key: e for e in GoogleEvent.objects.all()}
        changes = 0
        for key, body in wanted.items():
            fingerprint = _fingerprint(body)
            current = known.pop(key, None)
            if current and current.fingerprint == fingerprint:
                continue
            if current:
                google.request("PUT", google.calendar_url(conn.calendar_id, f"/{current.google_id}"), token, body=body)
                current.fingerprint, current.updated_at = fingerprint, timezone.now()
                current.save()
            else:
                created = google.request("POST", google.calendar_url(conn.calendar_id), token, body=body)
                GoogleEvent.objects.create(key=key, google_id=created["id"], fingerprint=fingerprint)
            changes += 1
        from apps.core import modules

        keep_trips = not modules.on("travel")  # P2f: Travel off = flights and pickups already in Google stay as they are
        for leftover in known.values():  # cancelled, deleted or out of range in the CRM: remove from Google
            if keep_trips and leftover.key.startswith("travel:"):
                continue
            google.request("DELETE", google.calendar_url(conn.calendar_id, f"/{leftover.google_id}"), token)
            leftover.delete()
            changes += 1
    except google.GoogleError as exc:
        conn.last_error, conn.last_error_at = str(exc)[:1000], timezone.now()
        conn.save()
        raise
    conn.last_sync, conn.last_error = timezone.now(), ""
    conn.save()
    return changes
