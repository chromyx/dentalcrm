"""The few Google OAuth and Calendar API calls the CRM needs. Standard library only; every call has a timeout.
Tests replace `request` with fake answers, so nothing here talks to Google during tests."""

import json
import urllib.error
import urllib.parse
import urllib.request

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
API = "https://www.googleapis.com/calendar/v3"
SCOPE = "https://www.googleapis.com/auth/calendar"


class GoogleError(Exception):
    """Google refused or could not be reached. The message never contains a key."""


def request(method, url, token=None, form=None, body=None):
    headers = {"Accept": "application/json"}
    data = None
    if form is not None:
        data = urllib.parse.urlencode(form).encode()
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    elif body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = f"Bearer {token}"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=headers, method=method), timeout=30) as r:
            raw = r.read().decode()
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as exc:
        if exc.code in (404, 410) and method == "DELETE":
            return {}  # already gone
        try:
            err = json.loads(exc.read().decode()).get("error")
            message = err.get("message") if isinstance(err, dict) else (err or "")
        except ValueError:
            message = ""
        raise GoogleError(message or f"Google answered with error {exc.code}.") from None
    except (urllib.error.URLError, TimeoutError, ValueError) as exc:
        raise GoogleError(f"Google could not be reached ({exc.__class__.__name__}).") from None


def auth_url(client_id, redirect_uri, state):
    return AUTH_URL + "?" + urllib.parse.urlencode({
        "client_id": client_id, "redirect_uri": redirect_uri, "response_type": "code", "scope": SCOPE + " email",
        "access_type": "offline", "prompt": "consent", "state": state, "include_granted_scopes": "true",
    })


def exchange_code(client_id, client_secret, code, redirect_uri):
    return request("POST", TOKEN_URL, form={"client_id": client_id, "client_secret": client_secret, "code": code,
                                            "redirect_uri": redirect_uri, "grant_type": "authorization_code"})


def access_token(client_id, client_secret, refresh_token):
    return request("POST", TOKEN_URL, form={"client_id": client_id, "client_secret": client_secret,
                                            "refresh_token": refresh_token, "grant_type": "refresh_token"})["access_token"]


def calendar_url(calendar_id, path=""):
    return f"{API}/calendars/{urllib.parse.quote(calendar_id, safe='')}/events{path}"
