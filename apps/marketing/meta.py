"""The few Meta Graph API calls the CRM needs. Standard library only; every call has a timeout.

Tests replace `get` with fake answers, so nothing here ever talks to Meta during tests.
"""

import http.client
import json
import socket
import urllib.error
import urllib.parse
import urllib.request

from django.conf import settings


class MetaError(Exception):
    """Meta refused or could not be reached. The message is safe to show (it never contains the key). `status` (posts):
    Meta's HTTP code, "network" (nothing reached Meta) or "unknown" (sent, but no readable answer)."""

    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


def _url(path, params):
    base = f"https://graph.facebook.com/{settings.META_GRAPH_VERSION}/"
    return base + path.lstrip("/") + "?" + urllib.parse.urlencode(params)


def get(path, token, **params):
    """One GET request; returns the decoded JSON or raises MetaError."""
    params = {k: (json.dumps(v) if isinstance(v, (dict, list)) else v) for k, v in params.items()}
    params["access_token"] = token
    url = path if path.startswith("https://") else _url(path, params)
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"Accept": "application/json"}), timeout=30) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as exc:
        try:
            message = json.loads(exc.read().decode()).get("error", {}).get("message", "")
        except ValueError:
            message = ""
        raise MetaError(message or f"Meta answered with error {exc.code}.") from None
    except (urllib.error.URLError, TimeoutError, ValueError) as exc:
        raise MetaError(f"Meta could not be reached ({exc.__class__.__name__}).") from None


def post(path, token, payload):
    """One POST with a JSON body (the key goes in the header, never in the address); returns the decoded JSON or raises
    MetaError. Used to send WhatsApp messages (apps/clinic/whatsapp.py)."""
    request = urllib.request.Request(_url(path, {}).rstrip("?"), data=json.dumps(payload).encode(), method="POST",
                                     headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json",
                                              "Accept": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=30) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as exc:
        try:
            message = json.loads(exc.read().decode()).get("error", {}).get("message", "")
        except ValueError:
            message = ""
        raise MetaError(message or f"Meta answered with error {exc.code}.", status=exc.code) from None
    except urllib.error.URLError as exc:
        if isinstance(exc.reason, (socket.gaierror, ConnectionRefusedError)):
            raise MetaError(f"Meta could not be reached ({exc.reason.__class__.__name__}).", status="network") from None
        # urllib also wraps some connection failures with an uncertain outcome. Sending again could duplicate it.
        raise MetaError(f"Meta's answer was lost ({exc.__class__.__name__}).", status="unknown") from None
    except (OSError, http.client.HTTPException, ValueError) as exc:  # sent, but the answer was lost or unreadable
        raise MetaError(f"Meta's answer was lost ({exc.__class__.__name__}).", status="unknown") from None


def get_all(path, token, limit_pages=50, **params):
    """Every item of a list, following Meta's "next" pages."""
    items, page = [], get(path, token, **params)
    for _ in range(limit_pages):
        items.extend(page.get("data", []))
        nxt = page.get("paging", {}).get("next")
        if not nxt:
            break
        page = get(nxt, token)
    return items
