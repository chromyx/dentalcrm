"""P2 (finish): going down and up between plans keeps the money, history, roles and core recalls; module jobs, links,
exports, calendar sync and tags follow the plan; a sent preventiv's PDF stays readable. Synthetic data only."""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.core.files.base import ContentFile
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from apps.core import modules
from apps.finance.models import Expense, Payment
from apps.people.models import FollowUp, Lead, Person

from .test_modules import arta, blocked, no_plan_in_settings, owner, plan  # noqa: F401 (fixtures)

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("no_plan_in_settings")]


def as_role(django_user_model, name, **flags):
    client = Client()
    client.force_login(django_user_model.objects.create_user(name, password="x" * 12, **flags))
    return client


def sent(version):
    """A version as if sent: locked, with its stored PDF (synthetic bytes)."""
    version.locked_at = timezone.now()
    version.pdf.save("synthetic.pdf", ContentFile(b"%PDF-1.4 synthetic"), save=False)
    version.save()
    return version


def test_a_sent_preventiv_stays_readable_and_nothing_else_does(owner, arta):
    plan("pro")
    owner.post(reverse("quotations:create", args=[arta.pk]))
    owner.post(reverse("quotations:create", args=[arta.pk]))
    old, draft = [q.versions.get() for q in arta.quotations.order_by("pk")]
    sent(old)

    plan("klinika")
    pdf = owner.get(reverse("quotations:pdf", args=[old.pk]))
    assert pdf.status_code == 200 and b"".join(pdf.streaming_content).startswith(b"%PDF")
    assert owner.get(reverse("quotations:pdf_file", args=[old.pk, "x.pdf"]), {"download": 1}).status_code == 200
    assert blocked(owner.post(reverse("quotations:pdf", args=[old.pk])))  # read only
    assert blocked(owner.get(reverse("quotations:pdf", args=[draft.pk])))  # a draft is not history
    assert blocked(owner.get(reverse("quotations:version", args=[old.pk])))  # the builder stays closed
    visits = owner.get(reverse("people:detail", args=[arta.pk]), {"tab": "visits"}).content.decode()
    assert reverse("quotations:version", args=[old.pk]) not in visits


def test_down_and_up_keep_money_tags_and_calendar_without_doubling(owner, arta):
    from apps.finance import services as finance
    from apps.gcal.models import GoogleConnection
    from apps.gcal.services import desired_events
    from apps.people.auto_tags import current_keys

    plan("pro")
    Payment.objects.create(person=arta, amount=Decimal("300.00"), currency="EUR")
    Expense.objects.create(person=arta, category="hotel", amount=Decimal("90.00"), currency="EUR",
                           date=timezone.localdate() + timedelta(days=3))
    pickup = Expense.objects.create(person=arta, category="transfer", amount=Decimal("25.00"), currency="EUR",
                                    starts_at=timezone.now() + timedelta(days=3))
    conn = GoogleConnection()
    before = {"csv": finance.export_csv(None, None), "paid": finance.money(arta)["paid"],
              "costs": finance.summary(arta), "rows": Expense.objects.count()}
    assert "hotel_booked" in current_keys(arta) and f"travel:{pickup.pk}" in desired_events(conn)

    plan("klinika")
    after = {"csv": finance.export_csv(None, None), "paid": finance.money(arta)["paid"],
             "costs": finance.summary(arta), "rows": Expense.objects.count()}
    assert after == before  # the money and the travel rows are kept and still counted
    assert owner.get(reverse("finance:overview")).status_code == 200
    assert "hotel_booked" not in current_keys(arta) and f"travel:{pickup.pk}" not in desired_events(conn)

    plan("pro")
    keys = [k for k in desired_events(conn) if k.startswith("travel:")]
    assert keys == [f"travel:{pickup.pk}"] and "hotel_booked" in current_keys(arta)


def test_jobs_already_queued_before_a_downgrade_do_nothing(monkeypatch):
    from apps.marketing import services as meta
    from apps.marketing import tasks as meta_tasks
    from apps.quotations import services as quotes
    from apps.quotations import tasks as quote_tasks

    calls = []
    monkeypatch.setattr(meta, "import_everything", lambda: calls.append("import"))
    monkeypatch.setattr(meta, "sync_leads", lambda: calls.append("leads"))
    monkeypatch.setattr(quotes, "expire_overdue", lambda: calls.append("expire") or 0)
    plan("pro")
    queued = [meta_tasks.import_everything, meta_tasks.sync_leads, quote_tasks.expire_preventivs]  # started under Pro
    plan("klinika")
    assert [job() for job in queued] == [0, 0, 0] and calls == []  # each job checks the plan when it runs
    plan("pro")
    for job in queued:
        job()
    assert calls == ["import", "leads", "expire"]  # once each, no catch-up run


def test_the_plan_allows_and_the_role_limits(arta, django_user_model):
    owner_c = as_role(django_user_model, "o", is_staff=True, is_superuser=True)
    admin = as_role(django_user_model, "a", is_staff=True)
    staff = as_role(django_user_model, "s")
    board, excel = reverse("people:lead_board"), reverse("people:lead_excel")

    plan("klinika", preventiva=True)
    assert staff.get(reverse("quotations:list")).status_code == 200
    for client in (owner_c, admin, staff):
        assert blocked(client.get(board))  # the plan says no, whatever the role
    assert blocked(owner_c.get(excel, {"download": 1}))

    plan("pro")
    assert admin.get(board).status_code == 200
    denied = staff.get(board)
    assert denied.status_code == 403 and not blocked(denied)  # the role says no: "ask an administrator"
    assert admin.get(excel, {"download": 1}).status_code == 403  # the leads Excel: the Owner's, unless given (ID9)
    assert owner_c.get(excel, {"download": 1}).status_code == 200


def test_core_recalls_and_the_full_export_stay_in_every_plan(owner, arta):
    FollowUp.objects.create(person=arta, due_on=timezone.localdate(), reason="Check-up 6 months")
    Lead.objects.create(person=Person.objects.create(first_name="Lea"))
    plan("klinika")
    assert "Check-up 6 months" in owner.get(reverse("people:coming_up")).content.decode()
    data = owner.get(reverse("core:data")).content.decode()
    assert "?download=all" in data and reverse("people:lead_excel") not in data
    full = owner.get(reverse("core:data"), {"download": "all"})
    assert full.status_code == 200  # the Owner's complete copy, leads and preventivi included (portability)
    plan("pro")
    assert reverse("people:lead_excel") in owner.get(reverse("core:data")).content.decode()


def test_meta_is_not_checked_or_alerted_while_it_is_off():
    from apps.core.services.system_check import check_connections
    from apps.marketing.models import MetaConnection

    MetaConnection.objects.create(pk=1, token_encrypted="synthetic", last_error="synthetic failure")
    plan("pro")
    assert [c.ok for c in check_connections() if c.name == "Meta"] == [False]
    plan("klinika")
    assert "Meta" not in [c.name for c in check_connections()]


def test_the_old_visit_form_opens_klinika_without_preventiva(owner, arta):
    plan("klinika")
    answer = owner.get(reverse("visits:create", args=[arta.pk]))
    assert answer.status_code == 302 and answer.url == reverse("clinic:register_for", args=[arta.pk])
    assert blocked(owner.post(reverse("visits:plan", args=[1])))
    plan("klinika", preventiva=True)
    assert owner.get(reverse("visits:create", args=[arta.pk])).status_code == 200


def test_an_unknown_plan_keeps_only_the_core(owner):
    plan("gold")
    assert modules.enabled() - set(modules.OWN) == set()
    assert owner.get(reverse("clinic:home")).status_code == 200
    assert blocked(owner.get(reverse("quotations:list")))
