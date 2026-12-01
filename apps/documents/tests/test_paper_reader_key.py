"""Old paper files: the reader key lets the AI reader fetch batches and send results, nothing else."""

import io
import json
import zipfile

import pytest
from django.urls import reverse

from apps.audit.models import AuditLog
from apps.documents.models import PaperFile, PaperReaderKey
from apps.documents.tests.test_paper_results import make_file
from apps.people.models import Person

pytestmark = pytest.mark.django_db


@pytest.fixture
def owner(django_user_model):
    return django_user_model.objects.create_user("owner_k", password="x" * 12, is_staff=True, is_superuser=True)


def make_key(client, owner):
    client.force_login(owner)
    body = client.post(reverse("documents:paper_reader_key"), {"action": "new"}).content.decode()
    key = body.split("<code", 1)[1].split(">", 1)[1].split("<", 1)[0]
    client.logout()
    return key


def auth(key):
    return {"HTTP_AUTHORIZATION": f"Bearer {key}"}


def test_key_is_shown_once_and_stored_only_as_a_fingerprint(client, owner):
    key = make_key(client, owner)
    assert key.startswith("pfr_") and len(key) > 40
    stored = PaperReaderKey.objects.get()
    assert key not in stored.key_hash
    client.force_login(owner)
    assert key not in client.get(reverse("documents:paper_files")).content.decode()
    assert key not in str(list(AuditLog.objects.values_list("changes", flat=True)))


def test_reader_gets_status_batch_and_sends_results_without_login(client, owner):
    key = make_key(client, owner)
    pf = make_file(2)
    status = client.get(reverse("documents:reader_status"), **auth(key)).json()
    assert status["waiting"] == 1 and status["photos_waiting"] == 2
    res = client.get(reverse("documents:reader_batch"), {"size": "20"}, **auth(key))
    assert res["Content-Type"] == "application/zip" and res["Cache-Control"] == "no-store"
    assert f"{pf.pk}_1.jpg" in zipfile.ZipFile(io.BytesIO(res.content)).namelist()
    res = client.post(reverse("documents:reader_results"), json.dumps({"files": [{"id": pf.pk, "first_name": "Ana"}]}),
                      content_type="application/json", **auth(key))
    assert res.status_code == 200 and res.json() == {"marked": 1, "errors": []}
    pf.refresh_from_db()
    assert pf.status == PaperFile.Status.READ
    assert AuditLog.objects.filter(object_id=str(pf.pk), action="update").first().user == owner
    bad = client.post(reverse("documents:reader_results"), json.dumps({"files": [{"id": 99999}]}),
                      content_type="application/json", **auth(key))
    assert bad.status_code == 400 and bad.json()["marked"] == 0
    assert client.get(reverse("documents:reader_batch"), **auth(key)).status_code == 204  # nothing waiting


def test_wrong_old_or_missing_key_gets_nothing_and_key_cannot_approve(client, owner):
    old = make_key(client, owner)
    key = make_key(client, owner)  # a new key turns the old one off
    pf = make_file(1, status=PaperFile.Status.READ)
    for headers in ({}, auth("pfr_wrong"), auth(old), {"HTTP_AUTHORIZATION": key}):
        assert client.get(reverse("documents:reader_status"), **headers).status_code == 404
    # the key opens nothing else: no review, no approval, no patient pages
    assert client.post(reverse("documents:paper_file_review", args=[pf.pk]), {"action": "approve", "first_name": "X"},
                       **auth(key)).status_code == 302  # sent to the login page
    assert not Person.objects.exists()


def test_key_stops_when_turned_off_or_owner_is_no_longer_owner(client, owner):
    key = make_key(client, owner)
    assert client.get(reverse("documents:reader_status"), **auth(key)).status_code == 200
    owner.is_superuser = False
    owner.save()
    assert client.get(reverse("documents:reader_status"), **auth(key)).status_code == 404
    owner.is_superuser = True
    owner.save()
    client.force_login(owner)
    client.post(reverse("documents:paper_reader_key"), {"action": "off"})
    client.logout()
    assert client.get(reverse("documents:reader_status"), **auth(key)).status_code == 404


def test_only_the_owner_can_make_a_key(client, django_user_model):
    admin = django_user_model.objects.create_user("admin_k", password="x" * 12, is_staff=True)
    client.force_login(admin)
    assert client.post(reverse("documents:paper_reader_key"), {"action": "new"}).status_code == 404
    assert not PaperReaderKey.all_objects.exists()


def test_key_stops_working_after_its_lifetime(client, owner):
    key = make_key(client, owner)
    stored = PaperReaderKey.objects.get()
    stored.created_at -= PaperReaderKey.LIFETIME
    stored.save()
    assert client.get(reverse("documents:reader_status"), **auth(key)).status_code == 404
    client.force_login(owner)
    assert "A reader key is on." not in client.get(reverse("documents:paper_files")).content.decode()
