"""S1: clinic onboarding readiness on the operator's panel. Registered → provisioned (by hand) → verified (the copy
answers now, as the confirmed installation) → ready (current package and trial, active billing, owner login after
provisioning, green checks, a fresh backup after provisioning). Missing, unreadable, old or future data never counts.
Synthetic clinics only; the "clinic's copy" is this test site (test_p2f.network)."""

from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.core import signing
from django.urls import reverse
from django.utils import timezone

from apps.backups.models import BackupRun, RestoreTest
from apps.core import control, plans
from apps.core.clinic_setup import readiness
from apps.core.models import ManagedClinic, Subscription

from .test_control import KEY
from .test_p2f import ONLINE_HOST, clean_settings, network, operator  # noqa: F401  (fixtures)

pytestmark = pytest.mark.django_db


# ---------- the rules, on a crafted answer ----------

def _clinic(**more):
    now = timezone.now()
    return ManagedClinic(**{"name": "Smile", "url": ONLINE_HOST, "plan": "klinika", "config_version": 1,
                            "acknowledged_version": 1, "provisioned_at": now - timedelta(days=1),
                            "installation_id": "inst-1", **more})


def _answer(**more):
    now = timezone.now()
    return {"now": now.isoformat(), "worker_seen": now.isoformat(), "installation_id": "inst-1", "applied": True, "trial_until": None,
            "billing_state": "open", "owner_login": (now - timedelta(hours=1)).isoformat(),
            "checks": [{"name": "Backups", "ok": True}, {"name": "Restore test", "ok": True}], "last_backup": (now - timedelta(hours=2)).isoformat(), **more}


def _without(key):
    answer = _answer()
    del answer[key]
    return answer


def test_a_healthy_answer_is_ready_and_explicit_null_means_no_trial():
    assert readiness(_clinic(), _answer())["stage"] == "ready"
    meta_ok = _answer()["checks"] + [{"name": "Meta", "ok": True}]
    assert readiness(_clinic(), _answer(checks=meta_ok))["stage"] == "ready"


# Build time-sensitive replies at execution, even if collection happened over ten minutes ago.
@pytest.mark.parametrize("make_answer", [
    lambda: _answer(last_backup=(timezone.now() + timedelta(days=2)).isoformat()),  # a backup in the future
    lambda: _answer(owner_login=(timezone.now() + timedelta(days=2)).isoformat()),  # a login in the future
    lambda: _answer(owner_login=(timezone.now() - timedelta(days=100)).isoformat()),  # before provisioning
    lambda: _answer(last_backup=(timezone.now() - timedelta(days=3)).isoformat()),  # too old
    lambda: _answer(last_backup=(timezone.now() - timedelta(days=2)).isoformat()),  # before provisioning
    lambda: _without("trial_until"),  # no trial expected, but the field is missing: not an answer
    lambda: _answer(billing_state="paused"), lambda: _answer(billing_state="grace"), lambda: _without("billing_state"),
    lambda: _answer(applied=False), lambda: _without("owner_login"), lambda: _without("last_backup"), lambda: _without("checks"),
    lambda: _answer(checks=_answer()["checks"] + [{"name": "Meta", "ok": False}]), lambda: _answer(checks="ok"), lambda: _answer(checks=[]),
    lambda: _answer(checks=[{"name": "Backups", "ok": True}]), lambda: _answer(checks=[{"name": "Restore test", "ok": True}]),
    lambda: _answer(last_backup="yesterday"), lambda: _answer(owner_login=(timezone.now() - timedelta(hours=1)).replace(tzinfo=None).isoformat()),
    lambda: _answer(trial_until="2027-01-31"),  # the copy has a trial the panel never asked for
], ids=["future_backup", "future_login", "login_before_provisioning", "old_backup", "backup_before_provisioning",
        "missing_trial_field", "paused", "grace", "missing_billing", "stale_package", "missing_owner_login",
        "missing_backup", "missing_checks", "red_check", "checks_not_a_list", "empty_checks", "no_restore_check",
        "no_backup_check", "unreadable_backup", "naive_login",
        "unexpected_trial"])
def test_verified_but_never_ready_on_missing_wrong_or_future_data(make_answer):
    assert readiness(_clinic(), make_answer())["stage"] == "verified"


@pytest.mark.parametrize("make_answer", [
    lambda: _answer(now=(timezone.now() - timedelta(hours=1)).isoformat()),  # an old (or replayed) answer
    lambda: _answer(now=(timezone.now() + timedelta(hours=1)).isoformat()), lambda: _without("now"), lambda: {"error": "no answer"}, lambda: None,
    lambda: _answer(installation_id="inst-2"), lambda: _without("installation_id"),
], ids=["old_answer", "future_answer", "no_time", "no_answer", "nothing", "mismatched_installation", "no_identity"])
def test_provisioned_but_not_verified_without_a_fresh_answer_from_the_confirmed_installation(make_answer):
    answer = make_answer()
    result = readiness(_clinic(), answer)
    assert result["stage"] == "provisioned"
    assert result["mismatch"] == (isinstance(answer, dict) and answer.get("installation_id") == "inst-2")


def test_trial_must_be_delivered_and_match():
    day = timezone.localdate() + timedelta(days=14)
    assert readiness(_clinic(trial_until=day), _answer(trial_until=day))["stage"] == "ready"
    assert readiness(_clinic(trial_until=day), _answer(trial_until=None))["stage"] == "verified"
    assert readiness(_clinic(trial_until=day, trial_pending=True), _answer(trial_until=day))["stage"] == "verified"


def test_registered_until_provisioned_by_hand_and_a_new_package_is_not_ready():
    assert readiness(_clinic(provisioned_at=None), _answer())["stage"] == "registered"
    assert readiness(_clinic(installation_id=""), _answer())["stage"] == "provisioned"  # never confirmed
    assert readiness(_clinic(config_version=2), _answer())["stage"] == "verified"  # v2 asked, v1 confirmed


def test_the_installation_id_is_stable_one_way_and_reading_it_writes_nothing(settings):
    first = control.installation_id()
    assert first == control.installation_id() and len(first) == 32 and settings.SECRET_KEY not in first
    settings.SECRET_KEY = "another-installation-" + "y" * 50
    assert control.installation_id() != first
    assert not Subscription.objects.exists()


# ---------- the panel, end to end, with this site as the clinic's copy ----------

@pytest.fixture
def smile(network, operator):
    clinic = control.add_clinic("Smile", ONLINE_HOST, KEY, "klinika")
    clinic.admin_username = "clinic_owner_synthetic"
    clinic.save(update_fields=["admin_username"])
    plans.save_request(clinic.pk, "klinika", {"preventiva": True}, "49", clinic.config_version)
    plans.sync(clinic.pk)
    clinic.refresh_from_db()
    assert not clinic.package_pending
    return clinic


def _steps(client, clinic):
    page = client.get(reverse("core:clinic_steps", args=[clinic.pk]))
    assert page.status_code == 200
    return page


def _stage(client, clinic):
    return _steps(client, clinic).context["ready"]["stage"]


def _owner_logs_in_and_backup_runs():
    from apps.core.tasks import worker_heartbeat

    worker_heartbeat()
    owner = get_user_model().objects.create_superuser("clinic_owner_synthetic", password="x" * 14)
    owner.last_login = timezone.now()
    owner.save(update_fields=["last_login"])
    BackupRun.objects.create(kind=BackupRun.Kind.choices[0][0], status=BackupRun.Status.OK, finished_at=timezone.now())
    RestoreTest.objects.create(status=RestoreTest.Status.OK, finished_at=timezone.now())  # the weekly restore test


def test_registered_provisioned_verified_ready_with_retries(client, network, smile):
    assert _stage(client, smile) == "registered"
    provisioned = reverse("core:clinic_provisioned", args=[smile.pk])
    client.post(provisioned)
    smile.refresh_from_db()
    first = smile.provisioned_at
    client.post(provisioned)  # pressed again (a lost answer): nothing moves
    smile.refresh_from_db()
    assert smile.provisioned_at == first and _stage(client, smile) == "provisioned"

    seen = _steps(client, smile).context["seen"]
    assert seen and control.installation_id() in _steps(client, smile).content.decode()
    identity = reverse("core:clinic_identity", args=[smile.pk])
    network["online"] = False  # interrupted: the copy does not answer while confirming
    client.post(identity, {"seen": seen})
    smile.refresh_from_db()
    assert smile.installation_id == ""
    network["online"] = True
    client.post(identity, {"seen": seen})  # tried again
    client.post(identity, {"seen": seen})  # and once more: still one confirmation
    smile.refresh_from_db()
    assert smile.installation_id == control.installation_id() and smile.identity_confirmed_at
    assert _stage(client, smile) == "verified"  # no owner login, no backup yet

    _owner_logs_in_and_backup_runs()
    assert _stage(client, smile) == "ready"
    assert "Ready" in client.get(reverse("core:clinics")).content.decode()

    plans.save_request(smile.pk, "pro", {}, None, smile.config_version)  # a newer package, not delivered yet
    assert _stage(client, smile) == "verified"


def test_same_display_names_cannot_share_one_installation(client, smile):
    twin = control.add_clinic("Smile", ONLINE_HOST, KEY, "klinika")  # same name, pointed at the same copy
    for clinic in (smile, twin):
        client.post(reverse("core:clinic_provisioned", args=[clinic.pk]))
    client.post(reverse("core:clinic_identity", args=[smile.pk]), {"seen": _steps(client, smile).context["seen"]})
    response = client.post(reverse("core:clinic_identity", args=[twin.pk]), {"seen": _steps(client, twin).context["seen"]},
                           follow=True)
    assert "already confirmed for another clinic" in response.content.decode()
    twin.refresh_from_db()
    assert twin.installation_id == "" and _stage(client, twin) == "provisioned"
    control.archive_clinic(smile)
    client.post(reverse("core:clinic_identity", args=[twin.pk]), {"seen": _steps(client, twin).context["seen"]})
    twin.refresh_from_db()
    assert twin.installation_id == control.installation_id()


def test_a_mismatched_installation_is_shown_and_never_replaces_the_confirmed_one(client, operator, smile, monkeypatch):
    client.post(reverse("core:clinic_provisioned", args=[smile.pk]))
    client.post(reverse("core:clinic_identity", args=[smile.pk]), {"seen": _steps(client, smile).context["seen"]})
    _owner_logs_in_and_backup_runs()
    assert _stage(client, smile) == "ready"
    confirmed = ManagedClinic.objects.get(pk=smile.pk).installation_id
    monkeypatch.setattr(control, "installation_id", lambda: "another-copy-installation-0000000")  # another copy answers
    page = _steps(client, smile)
    assert page.context["ready"]["stage"] == "provisioned" and page.context["ready"]["mismatch"]
    assert not page.context["seen"]  # nothing offered to confirm
    other = control.installation_id()
    assert other != confirmed
    forged = signing.dumps({"clinic": smile.pk, "id": other}, salt=f"identity:{operator.pk}")
    client.post(reverse("core:clinic_identity", args=[smile.pk]), {"seen": forged})
    assert ManagedClinic.objects.get(pk=smile.pk).installation_id == confirmed
    client.post(reverse("core:clinic_identity", args=[smile.pk]), {"seen": "tampered"})
    assert ManagedClinic.objects.get(pk=smile.pk).installation_id == confirmed


@pytest.mark.parametrize("seen", [None, "unknown", timedelta(minutes=-6), timedelta(minutes=1)])
def test_missing_or_stale_worker_blocks_readiness(seen):
    if isinstance(seen, timedelta):
        seen = (timezone.now() + seen).isoformat()
    assert readiness(_clinic(), _answer(worker_seen=seen))["stage"] == "verified"


def test_missing_owner_login_or_backup_keeps_it_verified(client, smile):
    from apps.core.tasks import worker_heartbeat

    worker_heartbeat()
    client.post(reverse("core:clinic_provisioned", args=[smile.pk]))
    client.post(reverse("core:clinic_identity", args=[smile.pk]), {"seen": _steps(client, smile).context["seen"]})
    get_user_model().objects.create_superuser("clinic_owner_synthetic", password="x" * 14)  # never logged in
    get_user_model().objects.create_superuser("support", password="x" * 14, last_login=timezone.now())
    BackupRun.objects.create(kind=BackupRun.Kind.choices[0][0], status=BackupRun.Status.OK, finished_at=timezone.now())
    RestoreTest.objects.create(status=RestoreTest.Status.OK, finished_at=timezone.now())
    assert _stage(client, smile) == "verified"
    owner = get_user_model().objects.get(username="clinic_owner_synthetic")
    owner.last_login = timezone.now()
    owner.save(update_fields=["last_login"])
    assert _stage(client, smile) == "ready"
    BackupRun.objects.all().delete()
    BackupRun.objects.create(kind=BackupRun.Kind.choices[0][0], status=BackupRun.Status.FAILED, finished_at=timezone.now())
    assert _stage(client, smile) == "verified"  # only a successful backup counts


def test_the_onboarding_pages_are_the_operators_only(client, django_user_model, smile):
    client.force_login(django_user_model.objects.create_superuser("clinic_admin_synthetic", password="x" * 14))
    for name in ("core:clinic_provisioned", "core:clinic_identity"):
        assert client.post(reverse(name, args=[smile.pk])).status_code == 404
    smile.refresh_from_db()
    assert smile.provisioned_at is None and smile.installation_id == ""


@pytest.mark.parametrize("state", [[], {"state": "paid"}])
def test_malformed_billing_cannot_crash_the_operator_page_or_mark_ready(state):
    assert readiness(_clinic(), _answer(billing_state=state))["stage"] == "verified"


def _provision_and_confirm(client, clinic):
    client.post(reverse("core:clinic_provisioned", args=[clinic.pk]))
    client.post(reverse("core:clinic_identity", args=[clinic.pk]), {"seen": _steps(client, clinic).context["seen"]})


def test_a_clinic_added_without_an_owner_name_counts_any_owner_login(client, smile):
    """DREAM was added before "New clinic" asked for the owner's login name: any Owner of its copy counts."""
    smile.admin_username = ""
    smile.save(update_fields=["admin_username"])
    _provision_and_confirm(client, smile)
    _owner_logs_in_and_backup_runs()  # an Owner with a name the panel never heard of
    assert _stage(client, smile) == "ready"
    smile.admin_username = "someone_else_synthetic"  # a name was given: only that very owner counts
    smile.save(update_fields=["admin_username"])
    assert _stage(client, smile) == "verified"


def test_the_steps_done_by_hand_tick_themselves(client, smile):
    page = _steps(client, smile)
    assert not any(done for _label, done in page.context["steps"]["manual"]) and 'data-manual="open"' in page.content.decode()
    _provision_and_confirm(client, smile)
    manual = _steps(client, smile).context["steps"]["manual"]
    assert [done for _label, done in manual[:5]] == [True] * 5 and manual[5][1] is False  # installed, no login yet
    _owner_logs_in_and_backup_runs()
    page = _steps(client, smile)
    assert page.context["steps"]["manual_done"] and 'data-manual="done"' in page.content.decode()
