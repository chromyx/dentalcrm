"""ID9: the Owner gives and takes back five exceptional actions per person; each change is in the history."""

import importlib
from datetime import date
from decimal import Decimal as D

import pytest
from django.apps import apps as registry
from django.urls import reverse
from django.utils import translation

from apps.accounts import privileges
from apps.audit.models import AuditLog
from apps.clinic import hours
from apps.clinic.tests.test_id6_hours import at, patient, wanted, working_doctor
from apps.core.models import ExchangeRate
from apps.finance import ledger
from apps.finance.models import Payment
from apps.people.models import Person

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def english():
    with translation.override("en"):
        yield


@pytest.fixture
def owner(django_user_model):
    return django_user_model.objects.create_superuser("own", email="own@example.com", password="x" * 12)


@pytest.fixture
def admin(django_user_model):
    return django_user_model.objects.create_user("adm", email="adm@example.com", password="x" * 12, is_staff=True)


def edit(client, user, ticked, reason=""):
    return client.post(reverse("accounts:user_edit", args=[user.pk]), {
        "action": "save", "username": user.username, "email": user.email, "is_active": "on",
        "role": "admin" if user.is_staff else "staff", "privileges": ticked, "privilege_reason": reason})


def test_the_owner_has_all_five_and_a_new_person_none(owner, admin, django_user_model):
    staff = django_user_model.objects.create_user("desk", password="x" * 12)
    for name in privileges.NAMES:
        assert privileges.has(owner, name) and not privileges.has(admin, name) and not privileges.has(staff, name)


def test_the_migration_keeps_what_each_role_could_do(owner, admin, django_user_model):
    staff = django_user_model.objects.create_user("desk", password="x" * 12)
    importlib.import_module("apps.accounts.migrations.0004_privileges").grant_today(registry, None)
    assert privileges.held(admin) == {"refunds", "merge", "schedule"}  # Admins did these before; exports and
    assert privileges.held(staff) == set() and privileges.held(owner) == set()  # corrections were the Owner's


def test_the_owner_grants_and_takes_back_with_the_reason_in_the_history(client, owner, admin):
    client.force_login(owner)
    page = client.get(reverse("accounts:user_edit", args=[admin.pk])).content.decode()
    assert 'name="privileges"' in page and "Merge two patient files" in page
    assert edit(client, admin, ["merge", "export"], "covers the Owner in August").status_code == 302
    assert privileges.held(admin) == {"merge", "export"}
    entry = AuditLog.objects.filter(object_id=str(admin.pk), changes__has_key="privileges").get()
    assert entry.user_label == "own" and entry.changes["reason"] == [None, "covers the Owner in August"]
    assert entry.changes["privileges"][0] == "—" and "Merge two patient files" in entry.changes["privileges"][1]
    edit(client, admin, ["export"])
    assert privileges.held(admin) == {"export"}
    last = AuditLog.objects.filter(object_id=str(admin.pk), changes__has_key="privileges").order_by("-id").first()
    assert "Merge" in last.changes["privileges"][0] and "Merge" not in last.changes["privileges"][1]
    edit(client, admin, ["export"])  # the same set: no new entry
    assert AuditLog.objects.filter(object_id=str(admin.pk), changes__has_key="privileges").count() == 2
    own_page = client.get(reverse("accounts:user_edit", args=[owner.pk])).content.decode()
    assert 'name="privileges"' not in own_page and "every exceptional action" in own_page


def test_only_the_owner_gives_privileges(client, admin):
    client.force_login(admin)
    assert edit(client, admin, list(privileges.NAMES)).status_code == 404
    assert privileges.held(admin) == set()


def test_a_revoked_merge_counts_on_the_next_click(client, owner, admin):
    keep, other = patient("Drita"), patient("Drita")
    privileges.grant(admin, ["merge"])
    client.force_login(admin)
    detail = reverse("people:detail", args=[keep.pk]) + "?tab=details"
    assert reverse("people:merge", args=[keep.pk]) in client.get(detail).content.decode()
    assert client.get(reverse("people:merge", args=[keep.pk])).status_code == 200
    privileges.grant(admin, [], "left the clinic")  # the same session, no new login
    assert reverse("people:merge", args=[keep.pk]) not in client.get(detail).content.decode()
    assert client.get(reverse("people:merge", args=[keep.pk])).status_code == 403
    assert client.post(reverse("people:merge", args=[keep.pk]), {"other": other.pk}).status_code == 403
    assert Person.objects.get(pk=other.pk).merged_into is None


def test_exports_for_who_holds_them_but_never_owner_only_people(client, admin):
    seen, hidden = patient("Arta"), patient("Vip", owner_only=True)
    ExchangeRate.objects.create(all_per_eur=D("100"))
    ledger.post(seen, D("100"), "EUR")
    ledger.post(hidden, D("900"), "EUR")
    client.force_login(admin)
    csv = reverse("finance:overview") + "?export=csv&period=all"
    assert client.get(reverse("core:patient_export", args=[seen.pk])).status_code == 403
    assert client.get(csv).status_code == 403
    assert "export=csv" not in client.get(reverse("finance:overview")).content.decode()
    privileges.grant(admin, ["export"])
    assert client.get(reverse("core:patient_export", args=[seen.pk])).status_code == 200
    assert client.get(reverse("core:patient_export", args=[hidden.pk])).status_code == 404
    text = client.get(csv).content.decode()
    assert "Arta" in text and "Vip" not in text
    data = client.get(reverse("core:data")).content.decode()
    assert data and "?download=all" not in data  # the full copy of every table stays the Owner's
    assert client.get(reverse("core:data") + "?download=all").status_code == 404


def test_closed_day_corrections_only_with_the_privilege(client, admin):
    ExchangeRate.objects.create(all_per_eur=D("100"))
    deposit = ledger.post(patient(), D("1000"), "EUR", date=date(2026, 3, 10))
    client.force_login(admin)
    url = reverse("finance:payment_correct", args=[deposit.pk])
    assert url not in client.get(reverse("finance:payment_edit", args=[deposit.pk])).content.decode()
    assert client.post(url, {"action": "remove", "reason": "typed twice"}).status_code == 403
    privileges.grant(admin, ["closed_day"])
    assert url in client.get(reverse("finance:payment_edit", args=[deposit.pk])).content.decode()
    client.post(url, {"action": "remove", "reason": "typed twice"})
    assert Payment.objects.filter(corrects=deposit, kind=Payment.Kind.REVERSAL).exists()


def test_refunds_only_with_the_privilege(admin):
    ExchangeRate.objects.create(all_per_eur=D("100"))
    deposit = ledger.post(patient(), D("200"), "EUR")
    with pytest.raises(Exception, match="Owner's permission"):
        ledger.return_credit(deposit, D("50"), user=admin, note="moving abroad")
    privileges.grant(admin, ["refunds"])
    assert ledger.return_credit(deposit, D("50"), user=admin, note="moving abroad").kind == Payment.Kind.REFUND


def test_schedule_override_only_with_the_privilege_and_the_doctor_still_answers(client, admin):
    doctor = working_doctor()
    doctor.set_code("482913")
    doctor.save()
    row = hours.ask(patient(), doctor, wanted(at(20)), None)
    client.force_login(admin)
    act = reverse("clinic:doctor_request_action", args=[row.pk])
    client.post(act, {"action": "agree"})
    row.refresh_from_db()
    assert not row.outcome  # no privilege: only the doctor's code answers
    privileges.grant(admin, ["schedule"])
    client.post(act, {"action": "agree"})
    row.refresh_from_db()
    assert row.outcome == "agreed" and not row.by_doctor
    other = hours.ask(patient("Besa"), doctor, wanted(at(21)), None)
    privileges.grant(admin, [])
    client.post(reverse("clinic:doctor_request_action", args=[other.pk]), {"action": "agree", "code": "482913"})
    other.refresh_from_db()
    assert other.outcome == "agreed" and other.by_doctor  # the doctor's own approval is unchanged
