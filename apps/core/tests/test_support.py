"""A1: Kartela support enters one clinic's copy from the panel: one-use link, Admin for an hour at most, recorded."""

from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.test import Client, override_settings
from django.urls import reverse
from django.utils import timezone

from apps.audit.models import AuditLog
from apps.core import control, support
from apps.core.models import Subscription, SupportSession, SupportVisit
from apps.core.services.pilot import last_seen, weekly_usage

from .test_control import KEY, _route_to_test_client, bearer, operator  # noqa: F401 - the operator fixture

pytestmark = pytest.mark.django_db


def _link(client):
    answer = client.post(reverse("core:control_support"), **bearer())
    assert answer.status_code == 200
    return answer.json()


@override_settings(KARTELA_CONTROL_KEY=KEY)
def test_a_link_logs_in_once_as_admin_for_an_hour_and_leave_ends_it(client):
    assert client.post(reverse("core:control_support"), **bearer("wrong")).status_code == 404
    data = _link(client)
    visit = SupportVisit.objects.get(pk=data["visit"])
    assert data["path"].split("/")[-2] not in visit.token_hash  # only the hash is kept

    page = client.get(data["path"], follow=True)
    user = get_user_model().objects.get(username=support.USERNAME)
    assert user.is_staff and not user.is_superuser and not user.has_usable_password()
    assert page.context["user"] == user and "Leave support" in page.content.decode()
    visit.refresh_from_db()
    assert visit.started_at and visit.ends_at == visit.started_at + support.LENGTH
    assert AuditLog.objects.filter(user=user, object_repr="Kartela support", changes__has_key="started_at").exists()
    assert Client().get(data["path"]).status_code == 404  # one use

    client.post(reverse("core:support_leave"))
    visit.refresh_from_db()
    assert visit.ended_at and visit.minutes == 1
    assert AuditLog.objects.filter(user=user, object_repr="Kartela support", changes__has_key="ended_at").exists()
    assert client.get(reverse("people:patient_list")).status_code == 302  # logged out


@override_settings(KARTELA_CONTROL_KEY=KEY)
def test_a_late_link_and_an_hour_over_end_support(client):
    late = _link(client)
    row = SupportVisit.objects.get(pk=late["visit"])
    row.link_until = timezone.now() - timedelta(seconds=1)
    row.save()
    assert client.get(late["path"]).status_code == 404

    data = _link(client)
    client.get(data["path"])
    visit = SupportVisit.objects.get(pk=data["visit"])
    visit.started_at -= timedelta(minutes=61)
    visit.ends_at -= timedelta(minutes=61)
    visit.save()
    assert client.get(reverse("people:patient_list")).url == reverse("accounts:login")
    visit.refresh_from_db()
    assert visit.ended_at == visit.ends_at and visit.minutes == 60

    # a support login without its visit (a password set by hand) is logged out at once
    user = get_user_model().objects.get(username=support.USERNAME)
    other = Client()
    other.force_login(user)
    assert other.get(reverse("people:patient_list")).url == reverse("accounts:login")


@override_settings(KARTELA_CONTROL_KEY=KEY, PAID_UNTIL=None, PAID_GRACE_DAYS=14)
def test_support_enters_a_paused_copy(client):
    Subscription.objects.create(paid_until=timezone.localdate() - timedelta(days=30))
    data = _link(client)
    assert client.get(data["path"]).status_code == 302
    assert client.get(reverse("people:patient_list")).status_code == 200


@override_settings(KARTELA_CONTROL_KEY=KEY)
def test_support_is_not_the_clinic_using_it(client):
    client.get(_link(client)["path"])
    assert support.USERNAME not in [u.username for u in last_seen()]
    assert weekly_usage(weeks=1)[0]["logins"] == 0
    assert Client().get(reverse("core:control_status"), **bearer()).json()["last_login"] is None


@override_settings(KARTELA_CONTROL_KEY=KEY, KARTELA_OPERATOR=True, PAID_UNTIL=None)
def test_the_panel_opens_support_and_counts_its_minutes(client, operator, monkeypatch):  # noqa: F811
    _route_to_test_client(monkeypatch)
    clinic = control.add_clinic("Smile Dental", "https://smile.kartela.al", KEY)
    page = reverse("core:clinics")
    assert "Support</button>" not in client.get(page).content.decode()  # not before its installation is confirmed
    assert client.post(reverse("core:clinic_support", args=[clinic.pk])).url == page
    assert not SupportSession.objects.exists()

    clinic.installation_id = control.installation_id()
    clinic.save()
    assert "Support</button>" in client.get(page).content.decode()
    target = client.post(reverse("core:clinic_support", args=[clinic.pk])).url
    assert target.startswith("https://smile.kartela.al/kartela/support/")
    session = SupportSession.objects.get()
    assert session.clinic == clinic and session.minutes is None

    visitor = Client()
    with override_settings(KARTELA_OPERATOR=False, KARTELA_OPERATOR_ID=0):  # the operator's browser on the clinic's copy
        visitor.get(target.removeprefix("https://smile.kartela.al"))
        visit = SupportVisit.objects.get(pk=session.visit)
        visit.started_at -= timedelta(minutes=12)
        visit.ends_at -= timedelta(minutes=12)
        visit.save()
        visitor.post(reverse("core:support_leave"))
    assert "13 min in 1 visit" in client.get(page).content.decode()  # a started minute counts
    session.refresh_from_db()
    assert session.minutes == 13


def test_the_support_account_is_not_one_of_the_clinic_s_users(client, django_user_model):
    from apps.core import support

    helper = support.support_user()
    client.force_login(django_user_model.objects.create_superuser("owner-users", password="x" * 12))
    assert support.USERNAME not in client.get(reverse("accounts:users")).content.decode()
    assert client.get(reverse("accounts:user_edit", args=[helper.pk])).status_code == 404
