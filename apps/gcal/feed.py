"""Calendar feed: a secret link any calendar app can subscribe to (iPhone, Google, Outlook, Samsung).

The same events as the Google Calendar sync (visits, appointments, calls and video calls, flights), with patients'
initials unless the clinic chose full names. Read only: changes are made in the CRM. The link is the only key, so it
can be renewed in Settings, which switches the old one off at once.
"""

import secrets
from datetime import datetime, timezone as dt_timezone

from django.utils import timezone

from .models import GoogleConnection
from .services import desired_events


def new_token():
    conn = GoogleConnection.get()
    conn.feed_token = secrets.token_urlsafe(32)
    conn.save(update_fields=["feed_token"])
    return conn.feed_token


def _text(value):
    return str(value).replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def _fold(line):
    """Lines longer than 75 bytes are continued on the next line with a space (the calendar format's rule)."""
    data, out = line.encode("utf-8"), []
    while len(data) > 75:
        cut = 75
        while (data[cut] & 0xC0) == 0x80:  # never split a letter
            cut -= 1
        out.append(data[:cut].decode("utf-8"))
        data = b" " + data[cut:]
    out.append(data.decode("utf-8"))
    return "\r\n".join(out)


def _when(name, value):
    if "date" in value:
        return f"{name};VALUE=DATE:{value['date'].replace('-', '')}"
    moment = datetime.fromisoformat(value["dateTime"]).astimezone(dt_timezone.utc)
    return f"{name}:{moment:%Y%m%dT%H%M%SZ}"


def ics(clinic_name):
    conn = GoogleConnection.get()
    stamp = f"{timezone.now().astimezone(dt_timezone.utc):%Y%m%dT%H%M%SZ}"
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//DentalCRM//Calendar feed//EN", "CALSCALE:GREGORIAN",
             "METHOD:PUBLISH", f"X-WR-CALNAME:{_text(clinic_name)}", "REFRESH-INTERVAL;VALUE=DURATION:PT15M",
             "X-PUBLISHED-TTL:PT15M"]
    # P2f: a subscribed calendar keeps its flights and pickups when Travel is off (no new ones can be made meanwhile)
    for key, body in desired_events(conn, travel=True).items():
        lines += ["BEGIN:VEVENT", f"UID:{key.replace(':', '-')}@dentalcrm", f"DTSTAMP:{stamp}",
                  _when("DTSTART", body["start"]), _when("DTEND", body["end"]), f"SUMMARY:{_text(body['summary'])}"]
        if body.get("description"):
            lines.append(f"DESCRIPTION:{_text(body['description'])}")
        if body.get("transparency") == "transparent":
            lines.append("TRANSP:TRANSPARENT")
        lines.append("END:VEVENT")
    lines.append("END:VCALENDAR")
    return "\r\n".join(_fold(line) for line in lines) + "\r\n"
