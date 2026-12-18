"""ID7: lab and scanner mail that was cut off, keeps failing, comes twice or belongs to another clinic: nothing half
reaches a chart, nothing is lost, and everything waiting is on one list with its source and reason. Synthetic only."""

import imaplib
from io import BytesIO

import pytest
from django.urls import reverse
from PIL import Image

from apps.clinic import lab, scans
from apps.clinic.lab import file_message
from apps.clinic.models import LabMailbox, MailTrouble, ScanIntake, ScanOrder
from apps.core import secrets
from apps.documents.models import Document
from apps.finance.models import BillIntake
from apps.people.models import Person

from .test_l2_scans import PDF, PNG, box, clinic, scan  # noqa: F401

pytestmark = pytest.mark.django_db


def jpeg():
    out = BytesIO()
    Image.effect_noise((400, 400), 90).convert("RGB").save(out, "JPEG")
    return out.getvalue()


JPEG = jpeg()


@pytest.mark.parametrize(("name", "data"), [("a.pdf", PDF[:len(PDF) // 2]), ("a.jpg", JPEG[:len(JPEG) // 2]),
                                            ("a.jpg", JPEG[:-2]), ("a.png", PNG[:-8])], ids=["pdf", "jpg", "jpg-end", "png"])
def test_a_file_cut_off_waits_and_the_full_one_sent_again_is_filed(clinic, name, data):
    order = clinic["order"]
    held = file_message(scan(order.code, files=((name, data),)))
    assert (held.status, held.reason) == ("review", "incomplete") and order.code in held.detail
    assert not Document.objects.exists() and ScanOrder.objects.get(pk=order.pk).status == "open"
    full = {"a.pdf": PDF, "a.jpg": JPEG, "a.png": PNG}[name]
    filed = file_message(scan(order.code, message_id="<again@lab>", files=((name, full),)))
    assert filed.status == "filed" and Document.objects.get().person == clinic["people"][1]
    held.refresh_from_db()
    assert held.status == "dismissed"  # the full one replaced it: nothing left to check


def test_one_cut_file_among_good_ones_holds_them_all(clinic):
    held = file_message(scan(clinic["order"].code, files=(("a.png", PNG), ("b.pdf", PDF[:200]))))
    assert held.reason == "incomplete" and "b.pdf" in held.detail and not Document.objects.exists()


def test_an_email_that_ends_in_the_middle_waits(clinic):
    raw = scan(clinic["order"].code)
    held = file_message(raw[:raw.rindex(b"--===")])  # the last boundary never arrived
    assert held.reason == "incomplete" and not Document.objects.exists()


# ---------- e-mails that fail, a mailbox that does not answer ----------

class Imap:
    """A synthetic mailbox {number: raw}; `down` refuses the login, an empty raw is listed but not sent."""

    def __init__(self, mails):
        self.mails, self.seen, self.down = mails, set(), False

    def __call__(self, host, timeout=None):
        return self

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def login(self, *args):
        if self.down:
            raise imaplib.IMAP4.error("synthetic: login refused")

    def select(self, *args):
        pass

    def search(self, *args):
        return "OK", [b" ".join(str(n).encode() for n in self.mails if n not in self.seen)]

    def fetch(self, num, what):
        raw = self.mails[int(num)]
        return "OK", [(b"", raw)] if raw else [None]

    def store(self, num, flags, flag):
        self.seen.add(int(num))


@pytest.fixture
def mailbox(box, monkeypatch):
    box.active, box.username, box.password_encrypted = True, "box@clinic.example", secrets.encrypt("synthetic")
    box.save()
    fake = Imap({})
    monkeypatch.setattr(lab.imaplib, "IMAP4_SSL", fake)
    return fake


@pytest.fixture
def admin(client, django_user_model):
    client.force_login(django_user_model.objects.create_user("admin1", password="x" * 12, is_staff=True))
    return client


def shown(client):
    return client.get(reverse("clinic:to_check")).content.decode()


def test_one_failing_email_is_shown_never_stops_the_others_and_closes_when_it_works(clinic, mailbox, admin, monkeypatch):
    bad, good = scan(message_id="<bad@lab>", subject="Skanim i keq"), scan(clinic["order"].code)
    mailbox.mails = {1: bad, 2: good, 3: b""}
    real = lab.file_message
    monkeypatch.setattr(lab, "file_message", lambda raw: (_ for _ in ()).throw(RuntimeError("Arta Sintetike")) if raw == bad else real(raw))
    assert lab.read_mailbox() == 1 and lab.read_mailbox() == 0
    assert mailbox.seen == {2} and Document.objects.count() == 1  # the bad one and the one not sent stay unread
    row = MailTrouble.objects.get()
    assert (row.tries, row.error, row.sender) == (2, "RuntimeError", "scan@lab.example")
    page = shown(admin)
    assert "Skanim i keq" in page and "fails every time" in page and "Arta Sintetike" not in page
    monkeypatch.setattr(lab, "file_message", real)
    lab.read_mailbox()
    row.refresh_from_db()
    assert row.closed_at and row.closed_by is None and 1 in mailbox.seen
    assert "fails every time" not in shown(admin) and "name found in the subject" in shown(admin)  # now an ordinary held scan


def test_a_person_closes_a_failing_email_and_it_is_not_tried_again(mailbox, admin, monkeypatch, client):
    tried = []
    mailbox.mails = {1: scan(message_id="")}
    monkeypatch.setattr(lab, "file_message", lambda raw: tried.append(1) or 1 / 0)
    lab.read_mailbox()
    url = reverse("clinic:trouble_close", args=[MailTrouble.objects.get().pk])
    assert admin.get(url).status_code == 405
    for _ in range(2):
        assert admin.post(url).status_code == 302
    lab.read_mailbox()
    assert len(tried) == 1 and mailbox.seen == {1} and "fails every time" not in shown(admin)


def test_a_mailbox_that_cannot_be_read_is_on_the_list_until_it_works(mailbox, admin):
    from datetime import timedelta

    from django.utils import timezone

    assert "cannot be read" not in shown(admin)
    mailbox.down = True
    lab.read_mailbox()
    first = LabMailbox.get().failing_since
    lab.read_mailbox()
    assert first and LabMailbox.get().failing_since == first and "cannot be read" in shown(admin)
    mailbox.down = False
    lab.read_mailbox()
    assert "cannot be read" not in shown(admin)
    LabMailbox.objects.update(last_checked=timezone.now() - timedelta(hours=2))  # the worker stopped
    assert "cannot be read" in shown(admin)


# ---------- the shared list ----------

def test_scans_and_bills_wait_on_one_list_with_source_and_reason_for_admins_only(clinic, admin, django_user_model, client):
    from apps.finance.tests.test_l1_intake import mail

    file_message(scan("AAA-XXXXXXXX-X", message_id="<s@lab>", subject="Pa kod"))
    file_message(mail(message_id="<b@lab>", checked=False))
    assert BillIntake.objects.get().status == "review"
    page = shown(admin)
    assert page.count("<article") == 2 and "Lab bill" in page and ">Scan<" in page
    assert "Not from the configured supplier source." in page and reverse("finance:bills_received") in page
    home = " ".join(admin.get(reverse("clinic:home")).content.decode().split())
    assert "2 to check" in home
    client.force_login(django_user_model.objects.create_user("desk", password="x" * 12))
    held = ScanIntake.objects.get()
    for url in (reverse("clinic:to_check"), reverse("clinic:scan_file", args=[held.pk, 1])):
        assert client.get(url).status_code == 403
    assert client.post(reverse("clinic:trouble_close", args=[1])).status_code == 403
    assert "to check" not in client.get(reverse("clinic:home")).content.decode()


def test_the_file_can_be_seen_while_it_waits_but_never_an_owner_only_one(clinic, admin, client, django_user_model):
    held = file_message(scan(files=(("a.pdf", PDF), ("b.png", PNG), ("c.stl", b"solid"))))
    for n, kind in ((1, "application/pdf"), (2, "image/png")):
        response = admin.get(reverse("clinic:scan_file", args=[held.pk, n]))
        assert response["Content-Type"] == kind and "no-store" in response["Cache-Control"]
    assert admin.get(reverse("clinic:scan_file", args=[held.pk, 3])).status_code == 404
    secret = clinic["people"][1]
    secret.owner_only = True
    secret.save()
    hidden = file_message(scan(clinic["order"].code, message_id="<o@lab>", files=(("x.pdf", PDF[:300]),)))
    assert hidden.reason == "incomplete" and clinic["order"].code not in shown(admin)
    assert admin.get(reverse("clinic:scan_file", args=[hidden.pk, 1])).status_code == 404
    client.force_login(django_user_model.objects.create_superuser("own", password="x" * 12))
    assert clinic["order"].code in shown(client)


# ---------- two clinics ----------

def test_another_clinics_scan_for_a_patient_with_the_same_name_never_reaches_this_chart(clinic, admin, box):
    """Clinic BBB has its own Arta Sintetike with the same phone; its scan comes here by mistake, then to its own copy."""
    box.scan_prefix = "BBB"
    box.save()
    theirs = scans.new_order(clinic["visits"][0]).code
    ScanOrder.objects.filter(code=theirs).delete()  # it exists only in the other clinic's copy
    box.scan_prefix = "AAA"
    box.save()
    held = file_message(scan(theirs))
    assert (held.reason, held.detail) == ("clinic", theirs) and not Document.objects.exists()
    assert "another clinic" in shown(admin) and Person.objects.count() == 2
    from django.core.exceptions import ValidationError

    with pytest.raises(ValidationError):
        scans.link(held, theirs, None)
    assert file_message(scan(clinic["order"].code, message_id="<ours@lab>")).status == "filed"
    assert Document.objects.get().person == clinic["people"][1]


def test_a_scan_opened_in_gmail_is_still_filed_and_a_handled_one_is_not_downloaded_again(clinic, mailbox):
    """Someone reads the lab mailbox in Gmail: the scan is filed all the same; next time it is skipped by Message-ID."""
    mailbox.mails = {1: scan(clinic["order"].code)}
    mailbox.seen = {1}  # already opened by a person (the fake lists everything; the real search no longer asks UNSEEN)
    fetched = []
    real = mailbox.fetch
    mailbox.fetch = lambda num, what: fetched.append(what) or real(num, what)
    mailbox.search = lambda *a: ("OK", [b"1"])
    assert lab.read_mailbox() == 1 and Document.objects.count() == 1
    fetched.clear()
    assert lab.read_mailbox() == 0 and fetched == ["(BODY.PEEK[HEADER.FIELDS (MESSAGE-ID)])"]
