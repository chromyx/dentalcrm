"""Codex's independent review of ID7 at 2873f94 (Kartela-UI/verify/REVIEW.md): its four tests as written, then the same
boundary for the other sources: bills, failing e-mails, addresses typed by hand, the history. Synthetic only."""

import pytest
from django.urls import reverse

from apps.audit import recorder
from apps.audit.models import AuditLog
from apps.clinic import scans
from apps.clinic.models import LabMailbox, MailTrouble, ScanIntake
from apps.finance.models import BillIntake

from .test_id7_recovery import PDF, admin, box, clinic, lab, mailbox, scan, shown  # noqa: F401

pytestmark = pytest.mark.django_db


# ---------- Codex's four ----------

def test_owner_only_review_preview(clinic, admin):
    patient = clinic["people"][1]
    patient.owner_only = True
    patient.save()
    code = clinic["order"].code
    held = lab.file_message(scan(code, header=None))
    assert held.reason == "source"
    assert admin.get(reverse("clinic:scan_file", args=[held.pk, 1])).status_code == 404
    assert code not in shown(admin)


def test_mailbox_search_declined(mailbox, admin):
    mailbox.search = lambda *a: ("NO", [None])
    lab.read_mailbox()
    assert LabMailbox.get().failing_since and "cannot be read" in shown(admin)


def test_mailbox_fetch_missing(mailbox, admin):
    mailbox.mails = {1: b""}
    lab.read_mailbox()
    assert LabMailbox.get().last_error
    assert "Nothing waiting." not in shown(admin)


def test_owner_only_file_type_review(clinic, admin):
    patient = clinic["people"][1]
    patient.owner_only = True
    patient.save()
    code = clinic["order"].code
    held = lab.file_message(scan(code, files=(("mesh.stl", b"solid"),)))
    assert held.reason == "type"
    assert code not in shown(admin)


# ---------- the same boundary everywhere ----------

@pytest.fixture
def secret(clinic):
    patient = clinic["people"][1]
    patient.owner_only = True
    patient.save()
    return clinic["order"].code


@pytest.fixture
def owner(django_user_model):
    from django.test import Client

    client = Client()
    client.force_login(django_user_model.objects.create_superuser("own", password="x" * 12))
    return client


def typed(code):
    """As a lab might type it: no dashes, other dashes, small letters."""
    return [code.replace("-", ""), code.replace("-", " – "), code.lower()]


@pytest.mark.parametrize("where", ["subject", "text", "file name", "0", "1", "2"])
def test_wherever_the_code_is_and_however_it_is_typed(secret, admin, owner, where):
    said = typed(secret)[int(where)] if where.isdigit() else secret
    place = {"subject": dict(subject=f"Sekrete {said}"), "text": dict(subject="Sekrete", body=f"Kodi {said}"),
             "file name": dict(subject="Sekrete", files=((f"{said}.pdf", PDF),))}.get(where, dict(subject=f"Sekrete {said}"))
    held = lab.file_message(scan("", header=None, **place))
    preview = reverse("clinic:scan_file", args=[held.pk, 1])
    assert "Sekrete" not in shown(admin) and admin.get(preview).status_code == 404
    assert "Sekrete" not in admin.get(reverse("clinic:scans")).content.decode()
    assert admin.post(reverse("clinic:scans"), {"action": "dismiss", "intake": held.pk}).status_code == 404
    assert "Sekrete" in shown(owner) and owner.get(preview).status_code == 200


def test_a_code_only_in_the_html_text(secret, admin):
    from email import message_from_bytes
    from email.mime.text import MIMEText

    msg = message_from_bytes(scan("", header=None, subject="Sekrete"))
    msg.attach(MIMEText(f"<p>Kodi <b>{secret}</b></p>", "html"))
    lab.file_message(msg.as_bytes())
    assert ScanIntake.objects.get().mentions == [secret] and "Sekrete" not in shown(admin)


def test_a_failing_email_and_a_bill_that_name_it(secret, admin, owner, mailbox, monkeypatch, django_user_model):
    from apps.finance.tests.test_l1_intake import mail

    mailbox.mails = {1: scan(secret, subject=f"Sekrete {secret}")}
    monkeypatch.setattr(lab, "file_message", lambda raw: 1 / 0)
    lab.read_mailbox()
    monkeypatch.undo()
    trouble = MailTrouble.objects.get()
    with recorder.system():  # as the mailbox job does: what arrives by itself is not in the history
        lab.file_message(mail(message_id="<b@lab>", subject=f"Fatura Sekrete {secret}", checked=False))
    bill = BillIntake.objects.get()
    received = reverse("finance:bills_received")
    assert "Sekrete" not in shown(admin) and "Sekrete" not in admin.get(received).content.decode()
    home = " ".join(admin.get(reverse("clinic:home")).content.decode().split())
    assert "0 to check" in home  # the count says nothing either
    assert admin.post(reverse("clinic:trouble_close", args=[trouble.pk])).status_code == 404
    assert admin.post(received, {"action": "dismiss", "intake": bill.pk}).status_code == 404
    assert admin.get(reverse("finance:bill_received_document", args=[bill.pk])).status_code == 404
    assert shown(owner).count("Sekrete") == 2 and "Sekrete" in owner.get(received).content.decode()
    bill.refresh_from_db()
    trouble.refresh_from_db()
    assert bill.status == "review" and trouble.closed_at is None

    owner.post(received, {"action": "dismiss", "intake": bill.pk})  # what the Owner does names nobody in the history
    owner.post(reverse("clinic:trouble_close", args=[trouble.pk]))
    assert AuditLog.objects.filter(content_type__model="billintake").exists()
    assert not [r for r in AuditLog.objects.exclude(content_type__model="person") if "Sekrete" in f"{r.object_repr} {r.changes}"]


def test_one_received_before_this_is_read_once_and_one_that_is_gone_stays_the_owners(secret, admin, owner, monkeypatch):
    old = lab.file_message(scan(secret, header=None))
    gone = lab.file_message(scan("", message_id="<g@lab>", header=None, subject="Humbur"))
    ScanIntake.objects.update(mentions=None)
    ScanIntake.objects.filter(pk=gone.pk).update(original="lab-mail/not-there.eml")
    reads, real = [], scans._message
    monkeypatch.setattr(scans, "_message", lambda row: reads.append(row.pk) or real(row))
    for _ in range(3):
        assert secret not in shown(admin) and "Humbur" not in shown(admin)
    assert reads.count(old.pk) == 1 and "Humbur" in shown(owner)


def test_nothing_is_hidden_or_read_again_without_owner_only_orders(clinic, admin, monkeypatch):
    lab.file_message(scan(clinic["order"].code, header=None))
    monkeypatch.setattr(scans, "_message", lambda row: 1 / 0)
    assert clinic["order"].code in shown(admin)


def test_a_missing_email_warns_until_a_check_gets_them_all(mailbox, clinic, admin):
    mailbox.mails = {1: b"", 2: scan(clinic["order"].code)}
    lab.read_mailbox()
    first = LabMailbox.get().failing_since
    assert "did not send every e-mail" in shown(admin) and ScanIntake.objects.get().status == "filed"
    lab.read_mailbox()
    assert LabMailbox.get().failing_since == first
    mailbox.mails[1] = scan("", message_id="<late@lab>")
    lab.read_mailbox()
    assert LabMailbox.get().failing_since is None and "did not send every e-mail" not in shown(admin)
