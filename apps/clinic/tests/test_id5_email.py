"""ID5: e-mail as the channel after a sure WhatsApp refusal, through Django's real SMTP backend with a fake
`smtplib.SMTP`: no connection is made. Fictional patients."""

import smtplib
from datetime import timedelta
from email import message_from_bytes

import pytest
from django.conf import settings as django_settings

from apps.clinic import messaging, whatsapp
from apps.clinic.models import Message
from apps.marketing.meta import MetaError

from .test_whatsapp import NOW, checkup, config  # noqa: F401

pytestmark = pytest.mark.django_db
S = Message.Status
TO = "besa@example.test"


@pytest.fixture
def smtp(monkeypatch, settings, config):
    """The mail server: `script` holds what each sending does (an exception, or None = accepted)."""
    settings.MESSAGES_LIVE = True
    settings.EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"

    def refuse(path, token, payload):
        raise MetaError("not a WhatsApp number", status=400)

    class Server:
        script, mails, options, connect = [], [], {}, None

        def __init__(self, host, port, **options):
            Server.options = options
            if Server.connect:
                raise Server.connect

        def sendmail(self, sender, to, content):
            problem = Server.script.pop(0) if Server.script else None
            if problem:
                raise problem
            Server.mails.append((to, message_from_bytes(content)))

        def quit(self):
            raise smtplib.SMTPServerDisconnected("closed first")  # common, and after the mail was accepted

        def close(self):
            pass

    monkeypatch.setattr(whatsapp.meta, "post", refuse)
    monkeypatch.setattr(smtplib, "SMTP", Server)
    return Server


def run(minutes=0):
    messaging.run(NOW + timedelta(minutes=minutes))
    return Message.objects.get()


def test_a_sure_whatsapp_refusal_goes_once_by_email(smtp, config):
    checkup(consent_email=True, email=TO)
    message = run()
    assert (message.status, message.channel) == (S.SENT, "email")  # accepted by the mail server, not "delivered"
    assert run(5).attempts.count() == 2 and len(smtp.mails) == 1
    to, mail = smtp.mails[0]
    assert to == [TO] and config.clinic_key not in mail.as_string()  # the key of the number hashes stays here
    assert smtp.options["timeout"] == django_settings.EMAIL_TIMEOUT  # a silent server never holds the worker


@pytest.mark.parametrize("problem", [
    smtplib.SMTPRecipientsRefused({TO: (451, b"greylisted")}),
    smtplib.SMTPSenderRefused(421, b"busy", "crm@localhost"),
    smtplib.SMTPDataError(452, b"try later"),
])
def test_a_temporary_refusal_is_tried_again_inside_the_hours(smtp, config, problem):
    config.send_until = "10:10"  # NOW is 10:00: the next try, at 10:15, falls in the quiet hours
    config.save()
    checkup(consent_email=True, email=TO)
    smtp.script.append(problem)
    message = run()
    assert (message.status, message.channel) == (S.PENDING, "email")
    assert run(15).status == S.PENDING and not smtp.mails
    assert run(60 * 24).status == S.SENT and len(smtp.mails) == 1


def test_consent_withdrawn_before_the_next_try_stops_it(smtp):
    person = checkup(consent_email=True, email=TO).person
    smtp.script.append(smtplib.SMTPDataError(451, b"try later"))
    run()
    person.consent_email = False
    person.save()
    run(15)
    assert run(60).status not in (S.SENT, S.PENDING) and not smtp.mails


def test_an_unreachable_mail_server_is_retried_then_fails(smtp):
    checkup(consent_email=True, email=TO)
    smtp.connect = TimeoutError()
    assert run().status == S.PENDING
    run(15)
    assert run(45).status == S.FAILED and not smtp.mails


@pytest.mark.parametrize(("problem", "expected"), [
    (smtplib.SMTPRecipientsRefused({TO: (550, b"no such user")}), S.FAILED),
    (smtplib.SMTPDataError(554, b"spam"), S.FAILED),
    (smtplib.SMTPServerDisconnected("lost after DATA"), S.UNKNOWN),  # it may have gone: staff decide
    (TimeoutError(), S.UNKNOWN),
    (smtplib.SMTPDataError(-1, b"unreadable"), S.UNKNOWN),  # an answer after DATA that is no refusal
    (smtplib.SMTPDataError(251, b"ok"), S.UNKNOWN),
])
def test_a_final_refusal_fails_and_a_lost_answer_is_never_resent(smtp, problem, expected):
    checkup(consent_email=True, email=TO)
    smtp.script.append(problem)
    assert run().status == expected
    for minutes in (15, 45, 120):
        assert run(minutes).status == expected
    assert not smtp.mails


@pytest.mark.parametrize("case", ["no consent", "fallback off"])
def test_no_email_without_consent_or_with_fallback_off(smtp, config, case):
    config.fallback = case != "fallback off"
    config.save()
    checkup(consent_email=case != "no consent", email=TO)
    assert run().status == S.FAILED and not smtp.mails
