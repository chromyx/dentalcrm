"""N1: the providers behind each channel. `send` returns the provider's message ID or raises
Retry (nothing was sent: try again later), Failed (surely not delivered: another agreed channel may be used) or
Unknown (it may have gone: never sent again by itself, staff decide).

Without MESSAGES_LIVE=true on the server every channel uses the test provider: nothing leaves the CRM. Tests and the
isolated test copy only ever use it. A real SMS provider is not chosen yet (owner's decision), so SMS works only there.
"""

import hashlib
import smtplib
import threading

from django.conf import settings
from django.core.mail import EmailMessage, get_connection

from apps.marketing.meta import MetaError


class Retry(Exception):
    pass


class Failed(Exception):
    pass


class Unknown(Exception):
    pass


# ---------- the test provider (synthetic: process memory only) ----------
TEST_SENT = []  # {"channel", "to", "text", "key"} of each message that "went"
TEST_SCRIPT = []  # outcomes for the next sends: "retry", "failed", "unknown", "delivered"; empty = accepted
_test_lock = threading.Lock()


def _test(message, key, **_):
    with _test_lock:
        outcome = TEST_SCRIPT.pop(0) if TEST_SCRIPT else "ok"
        if outcome == "retry":
            raise Retry("test provider: not reachable")
        if outcome == "failed":
            raise Failed("test provider: refused the number")
        if not any(m["key"] == key for m in TEST_SENT):  # like a provider's idempotency key
            TEST_SENT.append({"channel": message.channel, "to": message.to, "text": message.text, "key": key})
        if outcome == "unknown":
            raise Unknown("test provider: the answer was lost")
        # from the key, not a counter: worker processes and restarts never repeat an ID, so replies find their message
        return "test-" + hashlib.sha256(key.encode()).hexdigest()[:16]


# ---------- WhatsApp: Meta's Cloud API ----------
def _meta(message, key, params=(), **_):
    from .models import WhatsAppSettings
    from .whatsapp import send_template

    config = WhatsAppSettings.get()
    if message.kind == "wait" and not config.wait_template:
        raise Failed("Waiting list template missing")
    try:
        return send_template(config, message.to, getattr(config, f"{message.kind}_template"), params, message.language)
    except MetaError as exc:
        if exc.status in ("network", 429):  # Meta got nothing, or asked to wait
            raise Retry(str(exc)) from None
        if isinstance(exc.status, int) and exc.status < 500:  # refused: wrong number, template not approved…
            raise Failed(str(exc)) from None
        raise Unknown(str(exc)) from None  # a lost answer or Meta's own error: it may have gone


# ---------- e-mail: the server's mail settings (EMAIL_URL) ----------
def _smtp(message, key, subject="", **_):
    connection = get_connection()
    try:
        connection.open()
    except OSError as exc:  # the mail server could not be reached: nothing was sent
        raise Retry(exc.__class__.__name__) from None
    try:
        EmailMessage(subject, message.text, None, [message.to], connection=connection,
                     # hashed: the key holds clinic_key, which also protects the stored number hashes
                     headers={"Message-ID": f"<{hashlib.sha256(key.encode()).hexdigest()}@kartela>"}).send()
    except (smtplib.SMTPRecipientsRefused, smtplib.SMTPSenderRefused, smtplib.SMTPDataError) as exc:
        refused = getattr(exc, "recipients", None)
        codes = [code for code, _text in refused.values()] if refused else [exc.smtp_code]
        kinds = {code // 100 for code in codes}
        # 4xx: refused for now (greylisting, busy), nothing was accepted; 5xx: refused for good; else no clear answer
        raise (Retry if kinds == {4} else Failed if kinds == {5} else Unknown)(exc.__class__.__name__) from None
    except OSError as exc:  # SMTP errors included: the server may have taken it
        raise Unknown(exc.__class__.__name__) from None
    finally:
        connection.close()
    return key


SENDERS = {"test": _test, "meta": _meta, "smtp": _smtp}


def provider_for(channel, config):
    """The provider a channel uses here, or None when it cannot send (switched off, or not set up for real)."""
    from .models import WhatsAppSettings

    if channel not in config.channels:
        return None
    if not settings.MESSAGES_LIVE:
        return "test"
    if channel == "whatsapp":
        return "meta" if WhatsAppSettings.get().ready else None
    if channel == "email":
        return None if settings.EMAIL_BACKEND.endswith("console.EmailBackend") else "smtp"
    return None  # SMS: no real provider chosen yet


def send(provider, message, key, **extra):
    return SENDERS[provider](message, key, **extra)
