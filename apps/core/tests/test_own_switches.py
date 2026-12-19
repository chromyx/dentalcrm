"""A3: the clinic's own switches for the lab mailbox, the waiting list and quotation follow-ups (Settings → Features).
On by default; off hides the tab or tile, refuses the pages and makes their jobs do nothing, also those already queued."""

from html import unescape

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.clinic import lab, quote_queue, tasks, waitlist
from apps.clinic.models import LabMailbox, MessagingSettings
from apps.core import modules

from .test_modules import no_plan_in_settings, owner, plan  # noqa: F401 (fixtures)

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("no_plan_in_settings")]
PACKAGE = set(modules.SWITCHES) - set(modules.OWN)


def switch_off(*names):
    modules.save_choice(PACKAGE | (set(modules.OWN) - set(names)), modules.token())


def refused(response):
    return response.status_code == 403 and "Switched off by the clinic" in unescape(response.content.decode())


def test_on_by_default_in_every_package():
    assert set(modules.OWN) <= modules.enabled()
    plan("klinika")
    assert set(modules.OWN) - {"quote_followups"} <= modules.enabled()  # follow-ups need Quotations, as before
    assert not quote_queue.pro()


def test_lab_mailbox_off(owner, monkeypatch):
    assert owner.get(reverse("clinic:lab")).status_code == 200
    assert reverse("clinic:lab") in owner.get(reverse("core:settings")).content.decode()
    switch_off("lab_mail")
    assert refused(owner.get(reverse("clinic:lab")))
    assert reverse("clinic:lab") not in owner.get(reverse("core:settings")).content.decode()

    def never(*args, **kwargs):
        raise AssertionError("the mailbox must not be read")

    monkeypatch.setattr(LabMailbox, "ready", property(lambda self: True))
    monkeypatch.setattr(lab.imaplib, "IMAP4_SSL", never)
    monkeypatch.setattr("apps.clinic.scans.fetch_transfer", never)
    assert lab.read_mailbox() == 0
    assert tasks.fetch_transfer(1) is None  # a download queued before the switch
    box = LabMailbox.get()
    box.last_error = "old error"
    box.save()
    from apps.core.services.system_check import check_connections
    assert "Lab mailbox" not in [c.name for c in check_connections()]  # no alert about what is off


def test_waiting_list_off(owner):
    page = owner.get(reverse("clinic:home")).content.decode()
    assert reverse("clinic:waitlist") in page and waitlist.allowed()
    switch_off("waitlist")
    assert refused(owner.get(reverse("clinic:waitlist")))
    assert refused(owner.post(reverse("clinic:wait_decide", args=[1])))
    assert reverse("clinic:waitlist") not in owner.get(reverse("clinic:home")).content.decode()
    # the job asks the switch when it runs: no offer is planned and a queued offer message is not sent
    assert not waitlist.allowed() and waitlist.plan(MessagingSettings.get(), timezone.now()) == {}


def test_quotation_follow_ups_off(owner):
    plan("pro")
    config = MessagingSettings.get()
    config.quote_tasks = True
    config.save()
    assert quote_queue.pro() and reverse("clinic:quote_queue") in owner.get(reverse("clinic:home")).content.decode()
    switch_off("quote_followups")
    assert not quote_queue.pro()  # the 5-minute job and new quotations make no reminder
    assert refused(owner.get(reverse("clinic:quote_queue")))
    assert reverse("clinic:quote_queue") not in owner.get(reverse("clinic:home")).content.decode()
    assert "quotations" in {i.slug for i in owner.get(reverse("core:settings")).context["nav_items"]}  # Quotations stay
