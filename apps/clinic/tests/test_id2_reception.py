from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.clinic.models import ReceptionTask
from apps.visits.services import version
from .test_id1_replies import event, original, post, url  # noqa: F401
from .test_n1_messages import book, clean_provider, config  # noqa: F401

pytestmark = pytest.mark.django_db


@pytest.fixture
def task(client, url, original, django_user_model):
    client.force_login(django_user_model.objects.create_user("desk"))
    for uid in ["in1", "in1", "in2"]:
        assert post(client, url, event(original, id=uid, text={"body": "reschedule"})).status_code == 200
    row = ReceptionTask.objects.get()
    assert row.events.count() == 2
    assert row.due_at <= row.original_start
    return row


def act(client, task, action, when=None, **extra):
    data = dict(action=action, revision=task.revision, slot=version(task.appointment))
    if when:
        data["when"] = timezone.localtime(when).strftime("%Y-%m-%dT%H:%M")
    data.update(extra)
    response = client.post(reverse("clinic:reception_update", args=[task.pk]), data)
    task.refresh_from_db()
    return response.status_code


def test_move(client, task):
    assert client.get(reverse("clinic:reception")).status_code == 200
    assert act(client, task, "claim") == 302
    callback = timezone.now().replace(second=0, microsecond=0) + timedelta(hours=1)
    act(client, task, "callback", callback)
    assert task.due_at == callback
    new = task.original_start + timedelta(hours=3)
    act(client, task, "offer", new)
    assert task.proposed_at == new and task.appointment.starts_at == task.original_start
    act(client, task, "move")
    assert not task.closed_at
    act(client, task, "move", confirmed="yes")
    assert task.closed_at and task.appointment.starts_at == new
    act(client, task, "cancel", confirmed="yes")
    assert task.appointment.status == "planned" and task.events.count() == 6
    assert client.get(reverse("clinic:reception") + "?show=closed").status_code == 200


def test_concurrent_desk_and_clash(client, task, django_user_model):
    owner = django_user_model.objects.get(username="desk")
    revision = task.revision
    act(client, task, "claim")
    client.force_login(django_user_model.objects.create_user("second"))
    act(client, task, "claim", revision=revision)
    act(client, task, "cancel", confirmed="yes")
    assert task.owner == owner and not task.closed_at
    client.force_login(owner)
    new = task.original_start + timedelta(hours=3)
    act(client, task, "offer", new)
    book(task.person, new)
    act(client, task, "move", confirmed="yes")
    assert not task.closed_at and task.appointment.starts_at == task.original_start
    act(client, task, "release")
    assert task.owner is None
    act(client, task, "claim")
    act(client, task, "cancel", confirmed="yes")
    assert task.appointment.status == "cancelled" and task.closed_at


def test_stale_and_private(client, task):
    task.person.owner_only = True
    task.person.save()
    assert act(client, task, "claim") == 404
    assert client.get(reverse("clinic:reception")).context["page"].paginator.count == 0
    task.person.owner_only = False
    task.person.save()
    act(client, task, "claim")
    a = task.appointment
    a.starts_at += timedelta(hours=1)
    a.save()
    act(client, task, "cancel", confirmed="yes")
    assert task.appointment.status == "planned" and not task.closed_at
    act(client, task, "stale")
    assert task.closed_at and task.appointment.starts_at == a.starts_at


@pytest.mark.django_db(transaction=True)
def test_simultaneous_claims(task, django_user_model):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from django.db import connections
    from django.test import Client

    barrier = Barrier(2)
    desks = []
    for name in ("desk_a", "desk_b"):
        desk = Client()
        desk.force_login(django_user_model.objects.create_user(name))
        desks.append(desk)
    path = reverse("clinic:reception_update", args=[task.pk])
    data = {"action": "claim", "revision": task.revision, "slot": version(task.appointment)}

    def submit(desk):
        try:
            barrier.wait(timeout=10)
            return desk.post(path, data).status_code
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert list(pool.map(submit, desks)) == [302, 302]
    task.refresh_from_db()
    assert task.owner.username in ("desk_a", "desk_b")
    assert task.events.filter(action="claim").count() == 1


@pytest.mark.django_db(transaction=True)
def test_two_different_decisions_at_the_same_moment(client, task):
    """The same desk in two tabs: move in one, cancel in the other. One decision counts, whole."""
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from django.db import connections
    from django.test import Client

    act(client, task, "claim")
    new = task.original_start + timedelta(hours=3)
    act(client, task, "offer", new)
    data = {"revision": task.revision, "slot": version(task.appointment), "confirmed": "yes"}
    tabs, barrier = [Client(), Client()], Barrier(2)
    for tab in tabs:
        tab.cookies = client.cookies.copy()

    def decide(job):
        tab, action = job
        try:
            barrier.wait(timeout=10)
            return tab.post(reverse("clinic:reception_update", args=[task.pk]), {**data, "action": action}).status_code
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert list(pool.map(decide, zip(tabs, ["move", "cancel"]))) == [302, 302]
    task.refresh_from_db()
    a = task.appointment
    a.refresh_from_db()
    assert task.events.filter(action__in=["move", "cancel"]).count() == 1
    assert (task.outcome, a.status, a.starts_at) in [("move", "planned", new), ("cancel", "cancelled", task.original_start)]
