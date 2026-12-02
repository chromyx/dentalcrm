"""Backups of the database and private files, retention, and restore tests (spec §22). See docs/BACKUPS.md.

Format 3 (step A10b), incremental:
- every night: a full, encrypted database dump (small: well under 1 GB even after years);
- every private file is encrypted and stored in the backup storage ONCE, named by the SHA-256 fingerprint of its
  content (objects/ab/abcdef….enc). A file already stored is never uploaded again;
- every backup also stores an encrypted list "which path had which content that night", so any kept night can be
  restored exactly, even if the database is lost;
- when old backups expire, stored files that no kept backup needs any more are deleted.
Everything is built in a temporary folder and checked before being copied to the "backups" storage: a folder on the
clinic PC, a separate private bucket at another provider on the live server.
"""

import hashlib
import json
import os
import shutil
import subprocess
import tarfile
import tempfile
from datetime import timedelta
from pathlib import Path, PurePosixPath

import psycopg
from django.apps import apps
from django.conf import settings
from django.core.files import File
from django.core.files.storage import storages
from django.db import connection, transaction
from django.db.models import Sum
from django.utils import timezone

from . import crypto
from .models import BackupRun, BackupRunFile, FileFingerprint, RestoreTest, StoredFile

DAILY_KEEP_DAYS = 14  # the clinic's choice (2026-10-26): two weeks of daily backups
MONTHLY_KEEP = 12
DB_FILE, INDEX_FILE, MANIFEST = "db.dump.enc", "files.json.enc", "manifest.json"
FILES = (DB_FILE, INDEX_FILE, MANIFEST)
MEDIA_FILE = "media.tar.gz.enc"  # format 1/2 (before A10b): one archive of all files per backup
FORMAT = 3


class BackupError(Exception):
    pass


# ---------- storage helpers ----------

def backup_storage():
    return storages["backups"]


def private_storage():
    return storages["private"]


def walk(storage, path=""):
    """Every file in a storage (folder or bucket), as relative names."""
    try:  # buckets have no real folders, so never ask "does this folder exist?": just list it
        dirs, files = storage.listdir(path)
    except FileNotFoundError:  # a local folder that doesn't exist yet
        return
    for name in files:
        yield f"{path}/{name}" if path else name
    for d in dirs:
        yield from walk(storage, f"{path}/{d}" if path else d)


def _put(key, local_path, check_size=True):
    """Copy a file to the backup storage. The size check costs one request; it is skipped for stored photo copies
    (any upload error is still raised, and the weekly restore test checks every copy's fingerprint), because
    Backblaze B2's free plan allows only 2,500 such checks a day."""
    store = backup_storage()
    with open(local_path, "rb") as f:
        saved = store.save(key, File(f))
    if saved != key or (check_size and store.size(saved) != Path(local_path).stat().st_size):
        raise BackupError(f"Copying {key} to the backup storage failed.")


def _get(key, local_path):
    with backup_storage().open(key, "rb") as src, open(local_path, "wb") as dst:
        shutil.copyfileobj(src, dst)


def _delete(folder):
    store = backup_storage()
    for name in (*FILES, MEDIA_FILE):
        if store.exists(f"{folder}/{name}"):
            store.delete(f"{folder}/{name}")
    try:  # a local folder also leaves an empty directory behind
        shutil.rmtree(store.path(folder), ignore_errors=True)
    except NotImplementedError:
        pass


# ---------- helpers ----------

def _pg_env(db=None):
    """Connection details for pg_dump / pg_restore, passed through the environment (never on the command line)."""
    db = db or connection.settings_dict
    env = dict(os.environ)
    env.update({"PGHOST": db["HOST"] or "localhost", "PGPORT": str(db["PORT"] or 5432), "PGUSER": db["USER"],
                "PGPASSWORD": db["PASSWORD"], "PGDATABASE": db["NAME"]})
    return env


def _run(cmd, env):
    result = subprocess.run(cmd, env=env, capture_output=True, text=True)
    if result.returncode != 0:
        raise BackupError(f"{cmd[0]} failed: {result.stderr.strip()[:2000]}")
    return result.stdout


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _table_counts():
    """Rows per table for every model of this project, recorded so a restore can be compared."""
    counts = {}
    with connection.cursor() as cursor:
        for model in apps.get_models():
            if not model._meta.managed or model._meta.proxy:
                continue
            table = model._meta.db_table
            cursor.execute(f'SELECT count(*) FROM "{table}"')
            counts[table] = cursor.fetchone()[0]
    return counts


def _modified(store, name):
    try:
        return store.get_modified_time(name)
    except (NotImplementedError, OSError):
        return None


def _safe_relative(path):
    """Paths from a backup index are only ever restored inside the target folder."""
    p = PurePosixPath(path)
    if p.is_absolute() or ".." in p.parts or not p.parts:
        raise BackupError(f"Unsafe path in backup: {path!r}")
    return Path(*p.parts)


# ---------- incremental files ----------

def _store_file(name, tmp):
    """Make sure the current content of private file `name` is in the backup storage. Returns its StoredFile."""
    store = private_storage()
    size, modified = store.size(name), _modified(store, name)
    known = FileFingerprint.objects.filter(path=name).first()
    if known and known.size == size and known.modified == modified and modified is not None:
        sha = known.sha256
        stored = StoredFile.objects.filter(sha256=sha).first()
        if stored is not None:
            return stored
    plain = tmp / "plain"
    with store.open(name, "rb") as src, open(plain, "wb") as dst:
        shutil.copyfileobj(src, dst)
    sha = _sha256(plain)
    FileFingerprint.objects.update_or_create(path=name, defaults={"size": size, "modified": modified, "sha256": sha})
    stored = StoredFile.objects.filter(sha256=sha).first()
    if stored is None:
        stored = StoredFile(sha256=sha, size=size)
        # No "is it already there?" request first: a copy left from before a database restore has the same
        # content, so it is simply written again.
        crypto.encrypt_file(plain, tmp / "enc")
        _put(stored.key, tmp / "enc", check_size=False)
        stored.save()
    return stored


# ---------- backup ----------

def check_storage_address(storage=None):
    """A clear message instead of a network error when the backup bucket's address is a website, not its S3 address."""
    from urllib.parse import urlsplit

    endpoint = getattr(storage or backup_storage(), "endpoint_url", None) or ""
    host = urlsplit(endpoint).netloc.lower()
    if host in ("backblazeb2.com", "www.backblazeb2.com", "secure.backblaze.com"):
        raise BackupError(
            "BACKUP_STORAGE_ENDPOINT_URL is Backblaze's website, not the bucket's address. In Backblaze open "
            "Buckets, find the bucket's 'Endpoint' (like s3.eu-central-003.backblazeb2.com) and set "
            "BACKUP_STORAGE_ENDPOINT_URL=https://<that endpoint> and BACKUP_STORAGE_REGION=<the part after s3.>, "
            "e.g. eu-central-003. Then redeploy.")


def explain(exc):
    """The error as shown in Settings → Backups, with a plain hint when the storage refused access."""
    text = f"{type(exc).__name__}: {exc}"
    response = getattr(exc, "response", None)
    if isinstance(response, dict) and response.get("ResponseMetadata", {}).get("HTTPStatusCode") == 403:
        text += (" — The backup storage refused access (403). On Backblaze B2 this usually means a daily free limit "
                 "was reached: open Backblaze → Caps & Alerts and raise the cap for Class B transactions (cents a "
                 "month). Otherwise the application key was deleted or changed: check BACKUP_STORAGE_ACCESS_KEY_ID "
                 "and BACKUP_STORAGE_SECRET_ACCESS_KEY in Coolify (docs/BACKUPS.md).")
    return text[:4000]


def run_backup(kind=BackupRun.Kind.DAILY):
    """Full database dump + new or changed private files only; all encrypted and checked, then stored."""
    run = BackupRun.objects.create(kind=kind)
    stamp = timezone.localtime(run.started_at).strftime("%Y%m%d-%H%M%S")
    folder = f"{kind}/{stamp}-{run.pk}"
    try:
        check_storage_address()
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            out = tmp / "out"
            out.mkdir()
            dump = tmp / "db.dump"
            counts = _table_counts()
            _run(["pg_dump", "--format=custom", "--no-owner", "--no-acl", "--file", str(dump)], _pg_env())
            db_sha = _sha256(dump)
            crypto.encrypt_file(dump, out / DB_FILE)

            entries, uploaded_before = [], StoredFile.objects.count()
            for name in sorted(walk(private_storage())):
                stored = _store_file(name, tmp)
                entries.append({"path": name, "sha256": stored.sha256, "size": stored.size})
            index = tmp / "files.json"
            index.write_text(json.dumps(entries), encoding="utf-8")
            crypto.encrypt_file(index, out / INDEX_FILE)
            new_files = StoredFile.objects.count() - uploaded_before

            manifest = {
                "created": timezone.now().isoformat(), "kind": kind, "run": run.pk, "format": FORMAT,
                "sha256": {"db": db_sha, "index": _sha256(index)}, "media_files": len(entries),
                "media_bytes": sum(e["size"] for e in entries), "new_files": new_files, "tables": counts,
            }
            (out / MANIFEST).write_text(json.dumps(manifest, indent=2), encoding="utf-8")
            _check_dump(out, manifest)
            for name in FILES:
                _put(f"{folder}/{name}", out / name)
            run.db_bytes = (out / DB_FILE).stat().st_size
            run.media_bytes = manifest["media_bytes"]
            stored = {s.sha256: s for s in StoredFile.objects.filter(sha256__in={e["sha256"] for e in entries})}
            BackupRunFile.objects.bulk_create(
                [BackupRunFile(run=run, path=e["path"], stored=stored[e["sha256"]]) for e in entries], batch_size=1000)
        run.folder, run.media_files, run.counts = folder, len(entries), counts
        run.verified_at = timezone.now()
        run.status = BackupRun.Status.OK
    except Exception as exc:  # any failure is recorded and shown on the Today page
        run.status = BackupRun.Status.FAILED
        run.error = explain(exc)
        BackupRunFile.objects.filter(run=run).delete()
        try:
            _delete(folder)
        except Exception:  # noqa: BLE001 - nothing more to clean up
            pass
    run.finished_at = timezone.now()
    run.save()
    if run.status == BackupRun.Status.OK:
        prune()
    return run


def _check_dump(local_dir, manifest):
    """The database dump decrypts with the key, matches what was dumped, and is a readable PostgreSQL dump."""
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        crypto.decrypt_file(local_dir / DB_FILE, tmp / "db.dump")
        if _sha256(tmp / "db.dump") != manifest["sha256"]["db"]:
            raise BackupError("The decrypted database backup doesn't match what was backed up.")
        _run(["pg_restore", "--list", str(tmp / "db.dump")], _pg_env())


def verify(run):
    """Fetch a stored backup and check its database dump and file list again."""
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        for name in (DB_FILE, MANIFEST):
            _get(f"{run.folder}/{name}", tmp / name)
        manifest = json.loads((tmp / MANIFEST).read_text(encoding="utf-8"))
        _check_dump(tmp, manifest)
        if manifest.get("format", 1) >= 3:
            _read_index(run.folder, tmp, manifest)
    run.verified_at = timezone.now()
    return True


def _read_index(folder, tmp, manifest):
    _get(f"{folder}/{INDEX_FILE}", tmp / INDEX_FILE)
    crypto.decrypt_file(tmp / INDEX_FILE, tmp / "files.json")
    if _sha256(tmp / "files.json") != manifest["sha256"]["index"]:
        raise BackupError("The file list of this backup doesn't match what was backed up.")
    return json.loads((tmp / "files.json").read_text(encoding="utf-8"))


def prune(now=None):
    """Daily (and manual) backups are kept 30 days; the 12 newest monthly backups are kept. Records stay, files go.
    Stored files that no kept backup needs any more are deleted too."""
    now = now or timezone.now()
    ok = BackupRun.objects.filter(status=BackupRun.Status.OK)
    old = list(ok.filter(kind__in=[BackupRun.Kind.DAILY, BackupRun.Kind.MANUAL], started_at__lt=now - timedelta(days=DAILY_KEEP_DAYS)))
    old += list(ok.filter(kind=BackupRun.Kind.MONTHLY).order_by("-started_at")[MONTHLY_KEEP:])
    for run in old:
        if run.folder:
            _delete(run.folder)
        with transaction.atomic():
            BackupRunFile.objects.filter(run=run).delete()
            run.status = BackupRun.Status.PRUNED
            run.save()
    _delete_unused_files()
    return len(old)


def _delete_unused_files():
    still_needed = BackupRunFile.objects.values("stored_id")
    for stored in StoredFile.objects.exclude(pk__in=still_needed):
        store = backup_storage()
        if store.exists(stored.key):
            store.delete(stored.key)
        stored.delete()


# ---------- restore ----------

def _admin_dsn(db, dbname):
    return (f"host={db['HOST'] or 'localhost'} port={db['PORT'] or 5432} user={db['USER']} "
            f"password={db['PASSWORD']} dbname={dbname}")


def restore(run, target_db, media_dir=None, into_private_storage=False):
    """Restore a backup into `target_db` (a settings-style dict); files into `media_dir` and/or the private storage.

    Only `run.folder` is used, so a backup can be restored even when the database (and its records) is gone.
    Refuses the live database. Every restored file is checked against its fingerprint. Returns the number of files."""
    live = connection.settings_dict
    if target_db["NAME"] == live["NAME"] and target_db.get("HOST") == live.get("HOST"):
        raise BackupError("Refusing to restore over the live database. Restore into a separate one (see docs/BACKUPS.md).")
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        for name in (DB_FILE, MANIFEST):
            _get(f"{run.folder}/{name}", tmp / name)
        manifest = json.loads((tmp / MANIFEST).read_text(encoding="utf-8"))
        crypto.decrypt_file(tmp / DB_FILE, tmp / "db.dump")
        _run(["pg_restore", "--no-owner", "--no-acl", "--exit-on-error", "--dbname", target_db["NAME"], str(tmp / "db.dump")],
             _pg_env(target_db))
        extract_to = Path(media_dir) if media_dir else tmp / "files"
        extract_to.mkdir(parents=True, exist_ok=True)
        if manifest.get("format", 1) >= 3:
            for entry in _read_index(run.folder, tmp, manifest):
                target = extract_to / _safe_relative(entry["path"])
                target.parent.mkdir(parents=True, exist_ok=True)
                _get(f"objects/{entry['sha256'][:2]}/{entry['sha256']}.enc", tmp / "obj.enc")
                crypto.decrypt_file(tmp / "obj.enc", target)
                if _sha256(target) != entry["sha256"]:
                    raise BackupError(f"Restored file {entry['path']} doesn't match its fingerprint.")
        else:  # backups made before step A10b: one archive with all files
            _get(f"{run.folder}/{MEDIA_FILE}", tmp / MEDIA_FILE)
            crypto.decrypt_file(tmp / MEDIA_FILE, tmp / "media.tar.gz")
            with tarfile.open(tmp / "media.tar.gz", "r:gz") as tar:
                tar.extractall(extract_to, filter="data")  # "data" filter blocks unsafe paths
        restored = [p for p in extract_to.rglob("*") if p.is_file()]
        if into_private_storage:
            store = private_storage()
            for path in restored:
                name = str(path.relative_to(extract_to)).replace(os.sep, "/")
                if not store.exists(name):
                    with open(path, "rb") as f:
                        store.save(name, File(f))
        return len(restored)


def restore_test(run=None):
    """Restore the newest good backup into a throw-away database and compare every table and every file."""
    run = run or BackupRun.objects.filter(status=BackupRun.Status.OK).first()
    test = RestoreTest.objects.create(backup=run)
    live = connection.settings_dict
    test_db = {**live, "NAME": settings.RESTORE_TEST_DATABASE_NAME}
    try:
        if run is None:
            raise BackupError("There is no successful backup to test.")
        with tempfile.TemporaryDirectory() as tmp:
            _get(f"{run.folder}/{MANIFEST}", Path(tmp) / MANIFEST)
            manifest = json.loads((Path(tmp) / MANIFEST).read_text(encoding="utf-8"))
        with psycopg.connect(_admin_dsn(live, settings.RESTORE_TEST_ADMIN_DATABASE), autocommit=True) as admin:
            admin.execute(f'DROP DATABASE IF EXISTS "{test_db["NAME"]}"')
            admin.execute(f'CREATE DATABASE "{test_db["NAME"]}"')
        try:
            with tempfile.TemporaryDirectory() as media_dir:
                files = restore(run, test_db, media_dir)  # checks every file's fingerprint
                if files != manifest["media_files"]:
                    raise BackupError(f"Restored {files} files, expected {manifest['media_files']}.")
                test.files_checked = files
            with psycopg.connect(_admin_dsn(live, test_db["NAME"])) as restored:
                for table, expected in manifest["tables"].items():
                    got = restored.execute(f'SELECT count(*) FROM "{table}"').fetchone()[0]
                    if got != expected:
                        raise BackupError(f"Table {table}: restored {got} rows, expected {expected}.")
                    test.tables_checked += 1
        finally:
            with psycopg.connect(_admin_dsn(live, settings.RESTORE_TEST_ADMIN_DATABASE), autocommit=True) as admin:
                admin.execute(f'DROP DATABASE IF EXISTS "{test_db["NAME"]}" WITH (FORCE)')
        test.status = RestoreTest.Status.OK
    except Exception as exc:
        test.status = RestoreTest.Status.FAILED
        test.error = explain(exc)
    test.finished_at = timezone.now()
    test.save()
    return test


# ---------- status for the Today page and Settings ----------

def status():
    now = timezone.now()
    last_ok = BackupRun.objects.filter(status=BackupRun.Status.OK).first()
    last_run = BackupRun.objects.exclude(status=BackupRun.Status.RUNNING).first()
    last_test = RestoreTest.objects.exclude(status=RestoreTest.Status.RUNNING).first()
    problems = []
    if last_ok is None:
        problems.append("no_backup")
    elif last_ok.finished_at < now - timedelta(hours=26):
        problems.append("backup_old")
    if last_run and last_run.status == BackupRun.Status.FAILED:
        problems.append("backup_failed")
    if last_test is None or last_test.started_at < now - timedelta(days=8):
        problems.append("restore_test_old")
    elif last_test.status == RestoreTest.Status.FAILED:
        problems.append("restore_test_failed")
    return {"last_ok": last_ok, "last_run": last_run, "last_test": last_test, "problems": problems,
            "stored_files": StoredFile.objects.count(),
            "stored_bytes": StoredFile.objects.aggregate(total=Sum("size"))["total"] or 0}
