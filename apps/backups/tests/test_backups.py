"""Real backups and real restores against the test database (no mocks for the important parts).

Format 3 (A10b): full database dump every night; each private file stored once, by fingerprint.
"""

import io
import json
from datetime import timedelta
from pathlib import Path

import pytest
from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import storages
from django.urls import reverse
from django.utils import timezone

from apps.backups import crypto, service
from apps.backups.models import BackupRun, BackupRunFile, RestoreTest, StoredFile
from apps.people.models import Note, Person

# pg_dump runs as a separate program, so the data must really be committed: transactional tests.
pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture(autouse=True)
def empty_file_folders():
    """Database rows are reset between tests, files are not: start every test with empty test folders."""
    import shutil

    for root in (settings.PRIVATE_MEDIA_ROOT, settings.BACKUP_ROOT):
        shutil.rmtree(root, ignore_errors=True)
        Path(root).mkdir(parents=True, exist_ok=True)


def objects_in_backup_storage():
    return sorted(n for n in service.walk(storages["backups"], "objects"))


@pytest.fixture
def clinic_data():
    person = Person.objects.create(first_name="Backup", last_name="Patient")
    Note.objects.create(person=person, text="Allergic to penicillin — must survive a restore")
    person.photo.save("p.jpg", ContentFile(b"\xff\xd8\xff fake jpeg bytes of Backup Patient"), save=True)
    return person


def add_photo(name, content):
    storages["private"].save(name, ContentFile(content))


class TestIncremental:
    def test_unchanged_files_are_stored_once(self, clinic_data):
        add_photo("people/photos/second.jpg", b"second photo")
        first = service.run_backup("daily")
        assert first.status == "ok", first.error
        assert first.media_files == 2 and len(objects_in_backup_storage()) == 2

        second = service.run_backup("daily")
        assert second.status == "ok" and second.media_files == 2
        assert len(objects_in_backup_storage()) == 2  # nothing uploaded again
        manifest = json.loads(storages["backups"].open(f"{second.folder}/{service.MANIFEST}").read())
        assert manifest["new_files"] == 0

    def test_new_and_changed_files_only_are_added(self, clinic_data):
        service.run_backup("daily")
        add_photo("people/photos/new.jpg", b"brand new")
        storages["private"].delete(clinic_data.photo.name)
        add_photo(clinic_data.photo.name, b"edited content")  # same path, different content
        run = service.run_backup("daily")
        assert run.status == "ok"
        assert len(objects_in_backup_storage()) == 3  # old version kept for older backups + 2 new contents
        assert json.loads(storages["backups"].open(f"{run.folder}/{service.MANIFEST}").read())["new_files"] == 2

    def test_identical_files_share_one_stored_copy(self, clinic_data):
        add_photo("a/copy1.jpg", b"same bytes")
        add_photo("b/copy2.jpg", b"same bytes")
        run = service.run_backup("manual")
        assert run.media_files == 3 and StoredFile.objects.count() == 2

    def test_nothing_readable_without_the_key(self, clinic_data):
        run = service.run_backup("manual")
        store = storages["backups"]
        blobs = b"".join(store.open(n).read() for n in service.walk(store))
        assert b"penicillin" not in blobs and b"Backup Patient" not in blobs and b"people/photos" not in blobs
        manifest = store.open(f"{run.folder}/{service.MANIFEST}").read()
        assert b"penicillin" not in manifest and b"photos" not in manifest  # counts and fingerprints only


class TestRestore:
    def test_restore_test_really_restores_every_file_and_table(self, clinic_data):
        add_photo("people/photos/second.jpg", b"second photo")
        service.run_backup("daily")
        test = service.restore_test()
        assert test.status == "ok", test.error
        assert test.tables_checked > 10 and test.files_checked == 2

    def test_an_older_night_restores_its_own_files(self, clinic_data, tmp_path):
        from django.db import connection

        old = service.run_backup("daily")
        storages["private"].delete(clinic_data.photo.name)
        add_photo(clinic_data.photo.name, b"changed later")
        service.run_backup("daily")
        with __import__("psycopg").connect(service._admin_dsn(connection.settings_dict, "postgres"), autocommit=True) as admin:
            admin.execute('DROP DATABASE IF EXISTS "ddc_old_night"')
            admin.execute('CREATE DATABASE "ddc_old_night"')
        try:
            service.restore(old, {**connection.settings_dict, "NAME": "ddc_old_night"}, tmp_path)
        finally:
            with __import__("psycopg").connect(service._admin_dsn(connection.settings_dict, "postgres"), autocommit=True) as admin:
                admin.execute('DROP DATABASE IF EXISTS "ddc_old_night" WITH (FORCE)')
        assert (tmp_path / clinic_data.photo.name).read_bytes().endswith(b"Backup Patient")

    def test_restore_by_folder_without_database_records(self, clinic_data, tmp_path):
        from django.core.management import call_command

        run = service.run_backup("manual")
        from django.db import connection
        import psycopg
        with psycopg.connect(service._admin_dsn(connection.settings_dict, "postgres"), autocommit=True) as admin:
            admin.execute('DROP DATABASE IF EXISTS "ddc_by_folder"')
            admin.execute('CREATE DATABASE "ddc_by_folder"')
        try:
            call_command("restore_backup", folder=run.folder, database="ddc_by_folder", media_dir=str(tmp_path))
        finally:
            with psycopg.connect(service._admin_dsn(connection.settings_dict, "postgres"), autocommit=True) as admin:
                admin.execute('DROP DATABASE IF EXISTS "ddc_by_folder" WITH (FORCE)')
        assert (tmp_path / clinic_data.photo.name).exists()

    def test_tampered_stored_file_is_caught(self, clinic_data):
        run = service.run_backup("daily")
        stored = StoredFile.objects.get()
        path = Path(storages["backups"].path(stored.key))
        data = bytearray(path.read_bytes())
        data[-10] ^= 0xFF
        path.write_bytes(bytes(data))
        test = service.restore_test(run)
        assert test.status == "failed"

    def test_restore_test_catches_a_table_mismatch(self, clinic_data):
        run = service.run_backup("daily")
        manifest_path = Path(storages["backups"].path(f"{run.folder}/{service.MANIFEST}"))
        manifest = json.loads(manifest_path.read_text())
        manifest["tables"]["people_note"] = 999
        manifest_path.write_text(json.dumps(manifest))
        test = service.restore_test(run)
        assert test.status == "failed" and "people_note" in test.error

    def test_unsafe_paths_in_a_file_list_are_refused(self):
        for bad in ("../etc/passwd", "/etc/passwd", "a/../../x"):
            with pytest.raises(service.BackupError):
                service._safe_relative(bad)
        assert service._safe_relative("people/photos/a.jpg") == Path("people/photos/a.jpg")

    def test_restore_refuses_the_live_database(self, clinic_data, tmp_path):
        from django.db import connection

        run = service.run_backup("manual")
        with pytest.raises(service.BackupError):
            service.restore(run, dict(connection.settings_dict), tmp_path)


class TestRetention:
    def test_keeps_14_days_of_daily_and_12_monthly(self):
        now = timezone.now()

        def fake(kind, days_ago):
            run = BackupRun.objects.create(kind=kind, status="ok", folder=f"{kind}/fake-{days_ago}")
            storages["backups"].save(f"{run.folder}/{service.MANIFEST}", ContentFile(b"{}"))
            BackupRun.objects.filter(pk=run.pk).update(started_at=now - timedelta(days=days_ago))
            return run

        young, old = fake("daily", 13), fake("daily", 15)
        monthly = [fake("monthly", 30 * i) for i in range(14)]
        assert service.prune(now) == 3  # 1 old daily + 2 oldest monthly
        young.refresh_from_db()
        old.refresh_from_db()
        assert young.status == "ok" and old.status == "pruned"
        assert not storages["backups"].exists(f"{old.folder}/{service.MANIFEST}")
        assert BackupRun.objects.filter(kind="monthly", status="ok").count() == 12
        assert BackupRun.objects.get(pk=monthly[-1].pk).status == "pruned"

    def test_files_no_kept_backup_needs_are_deleted(self, clinic_data):
        first = service.run_backup("daily")
        storages["private"].delete(clinic_data.photo.name)
        add_photo(clinic_data.photo.name, b"replaced")
        service.run_backup("daily")
        assert len(objects_in_backup_storage()) == 2
        BackupRun.objects.filter(pk=first.pk).update(started_at=timezone.now() - timedelta(days=40))
        service.prune()
        assert len(objects_in_backup_storage()) == 1  # the old content belonged only to the expired backup
        assert StoredFile.objects.count() == 1 and not BackupRunFile.objects.filter(run=first).exists()


class TestFailuresAndStatus:
    def test_failed_backup_is_recorded_and_flagged(self, clinic_data, settings):
        settings.BACKUP_ENCRYPTION_KEY = ""
        run = service.run_backup("daily")
        assert run.status == "failed" and "BACKUP_ENCRYPTION_KEY" in run.error
        assert "backup_failed" in service.status()["problems"]

    def test_wrong_key_cannot_open_a_backup(self, clinic_data, tmp_path):
        run = service.run_backup("manual")
        with pytest.raises(crypto.BackupKeyError):
            crypto.decrypt_file(storages["backups"].path(f"{run.folder}/{service.DB_FILE}"), tmp_path / "x", key="F" * 43 + "=")

    def test_backups_made_before_kartela_still_open(self, tmp_path):
        """New files start with the Kartela header; files from the DREAM-only days (old header) restore as before."""
        plain = tmp_path / "plain.bin"
        plain.write_bytes(b"patient data" * 1000)
        crypto.encrypt_file(plain, tmp_path / "new.enc")
        assert (tmp_path / "new.enc").read_bytes().startswith(b"KRTBK1")
        old = tmp_path / "old.enc"
        old.write_bytes(b"DDCBK1" + (tmp_path / "new.enc").read_bytes()[6:])
        crypto.decrypt_file(old, tmp_path / "back.bin")
        assert (tmp_path / "back.bin").read_bytes() == plain.read_bytes()
        (tmp_path / "junk.enc").write_bytes(b"NOTOURS" * 10)
        with pytest.raises(crypto.BackupKeyError):
            crypto.decrypt_file(tmp_path / "junk.enc", tmp_path / "x")

    def test_status_problems(self):
        assert set(service.status()["problems"]) >= {"no_backup", "restore_test_old"}
        run = BackupRun.objects.create(kind="daily", status="ok", finished_at=timezone.now())
        RestoreTest.objects.create(backup=run, status="ok")
        assert service.status()["problems"] == []
        BackupRun.objects.filter(pk=run.pk).update(finished_at=timezone.now() - timedelta(hours=30))
        assert service.status()["problems"] == ["backup_old"]

    def test_pages_and_alert(self, client, django_user_model):
        client.force_login(django_user_model.objects.create_user("clinic", password="x" * 12, is_staff=True, is_superuser=True))
        assert "Backups need attention" in client.get(reverse("core:home")).content.decode()
        assert client.get(reverse("backups:page")).status_code == 200
        assert "Open Backups" in client.get(reverse("core:settings")).content.decode()

    def test_backups_page_is_for_administrators_only(self, client, django_user_model):
        client.force_login(django_user_model.objects.create_user("plain", password="x" * 12))
        assert client.get(reverse("backups:page")).status_code == 404
        assert "Backups need attention" not in client.get(reverse("core:home")).content.decode()

    def test_schedule_is_configured(self):
        assert {"backup-daily", "backup-monthly", "restore-test-weekly"} <= set(settings.CELERY_BEAT_SCHEDULE)

    def test_crypto_round_trip_large_file(self, tmp_path):
        src = tmp_path / "big.bin"
        src.write_bytes(io.BytesIO(bytes(range(256)) * 40000).getvalue())  # ~10 MB, several chunks
        crypto.encrypt_file(src, tmp_path / "big.enc")
        crypto.decrypt_file(tmp_path / "big.enc", tmp_path / "big.out")
        assert (tmp_path / "big.out").read_bytes() == src.read_bytes()


class TestBuckets:
    """The live setup: private files and backups in two separate S3-compatible buckets (simulated with moto)."""

    @pytest.fixture
    def buckets(self, settings):
        import boto3
        from moto import mock_aws

        with mock_aws():
            s3 = boto3.client("s3", region_name="eu-central-1")
            for name in ("ddc-private", "ddc-backups"):
                s3.create_bucket(Bucket=name, CreateBucketConfiguration={"LocationConstraint": "eu-central-1"})
            opts = {"access_key": "test", "secret_key": "test", "region_name": "eu-central-1", "default_acl": None,
                    "querystring_auth": True, "querystring_expire": 300, "file_overwrite": False}
            settings.STORAGES = {
                **settings.STORAGES,
                "private": {"BACKEND": "storages.backends.s3.S3Storage", "OPTIONS": {**opts, "bucket_name": "ddc-private"}},
                "backups": {"BACKEND": "storages.backends.s3.S3Storage",  # as in config/settings/prod.py
                            "OPTIONS": {**opts, "bucket_name": "ddc-backups", "file_overwrite": True}},
            }
            yield s3

    def keys(self, s3, bucket):
        return sorted(o["Key"] for o in s3.list_objects_v2(Bucket=bucket).get("Contents", []))

    def test_incremental_backup_and_restore_through_buckets(self, buckets):
        person = Person.objects.create(first_name="Cloud", last_name="Patient")
        person.photo.save("p.jpg", ContentFile(b"\xff\xd8\xff photo in a bucket"), save=True)
        assert any(k.startswith("people/photos/") for k in self.keys(buckets, "ddc-private"))

        run = service.run_backup("daily")
        assert run.status == "ok", run.error
        keys = self.keys(buckets, "ddc-backups")
        assert [k for k in keys if k.startswith(run.folder)] == sorted(f"{run.folder}/{n}" for n in service.FILES)
        assert len([k for k in keys if k.startswith("objects/")]) == 1

        second = service.run_backup("daily")
        assert len([k for k in self.keys(buckets, "ddc-backups") if k.startswith("objects/")]) == 1  # not re-uploaded
        body = buckets.get_object(Bucket="ddc-backups", Key=f"{second.folder}/{service.DB_FILE}")["Body"].read()
        assert b"Cloud" not in body

        test = service.restore_test(second)
        assert test.status == "ok", test.error
        assert test.files_checked == 1

    def test_new_photos_cost_no_checks_on_the_backup_bucket(self, buckets):
        """Backblaze B2's free plan allows 2,500 HeadObject requests a day, then answers 403 Forbidden (2026-12-02:
        about 1,000 new paper-file photos at 3 checks each stopped the backups). Only the 3 folder files are checked."""
        for i in range(5):
            storages["private"].save(f"documents/paper/{i}.jpg", ContentFile(f"photo {i}".encode()))
        heads = []
        client = storages["backups"].connection.meta.client
        client.meta.events.register("before-parameter-build.s3.HeadObject", lambda params, **kw: heads.append(params["Key"]))

        run = service.run_backup("daily")
        assert run.status == "ok", run.error
        assert sorted(heads) == sorted(f"{run.folder}/{n}" for n in service.FILES)
        assert len([k for k in self.keys(buckets, "ddc-backups") if k.startswith("objects/")]) == 5
        assert service.restore_test(run).status == "ok"

    def test_photo_is_served_through_the_app_not_a_public_link(self, buckets, client, django_user_model):
        person = Person.objects.create(first_name="Cloud", last_name="Patient")
        person.photo.save("p.jpg", ContentFile(b"\xff\xd8\xff photo"), save=True)
        assert "X-Amz-Expires=300" in person.photo.url  # any direct link is signed and expires in 5 minutes
        assert client.get(reverse("people:photo", args=[person.pk])).status_code == 302  # login first
        client.force_login(django_user_model.objects.create_user("clinic", password="x" * 12))
        response = client.get(reverse("people:photo", args=[person.pk]))
        assert b"".join(response.streaming_content) == b"\xff\xd8\xff photo"


def test_storage_refusal_gets_a_plain_explanation():
    from botocore.exceptions import ClientError

    refused = ClientError({"Error": {"Code": "403", "Message": "Forbidden"},
                           "ResponseMetadata": {"HTTPStatusCode": 403}}, "HeadObject")
    text = service.explain(refused)
    assert text.startswith("ClientError: An error occurred (403) when calling the HeadObject operation: Forbidden")
    assert "Caps & Alerts" in text and "BACKUP_STORAGE_ACCESS_KEY_ID" in text
    assert service.explain(ValueError("x")) == "ValueError: x"


def test_copies_left_from_before_a_database_restore_are_written_again(clinic_data):
    first = service.run_backup("daily")
    assert first.status == "ok", first.error
    # As after restoring an older database: the stored copies are in the bucket, but the records of them are not.
    BackupRunFile.objects.all().delete()
    StoredFile.objects.all().delete()
    from apps.backups.models import FileFingerprint

    FileFingerprint.objects.all().delete()
    second = service.run_backup("daily")
    assert second.status == "ok", second.error
    assert len(objects_in_backup_storage()) == 1 and service.restore_test(second).status == "ok"


def test_backblaze_website_address_gets_a_clear_message():
    class Fake:
        endpoint_url = "https://backblazeb2.com"

    with pytest.raises(service.BackupError, match="s3.eu-central-003.backblazeb2.com"):
        service.check_storage_address(Fake())
    Fake.endpoint_url = "https://s3.eu-central-003.backblazeb2.com"
    service.check_storage_address(Fake())  # the right address passes
