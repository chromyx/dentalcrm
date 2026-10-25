# Backups and restoring (spec §22)

## What is backed up, and when
| What | When | Kept |
|---|---|---|
| **Daily backup**: the whole database and all private files (photos, X-rays, PDFs, logo) | Every night at 02:30 | 30 days |
| **Monthly backup** | The 1st of each month at 03:30 | 12 months |
| **Restore test**: the newest backup is restored into a separate test database and compared | Every Sunday at 04:30 | History kept |
| Manual backup ("Back up now" in Settings → Backups, or the command below) | When you choose | 30 days |

Times are clinic time (Europe/Tirane). The jobs run by themselves in the background worker.

## How a backup is made
1. **Database:** `pg_dump` takes a consistent snapshot, even while people are working.
2. **Files:** all private files are packed into one archive.
3. **Encryption:** both are encrypted with **your backup key** (AES + an integrity check). Without the key a backup is unreadable, and a damaged or tampered file is detected.
4. **Verification:** the backup is **decrypted again straight away** and checked against fingerprints taken before encryption. The database dump is also checked for readability. Only then is it marked **OK**.
5. **Retention:** old backups past the periods above are removed automatically. The record that they existed stays.

A small `manifest.json` next to each backup holds only counts, sizes and fingerprints, never patient data.

## Restore tests
Every Sunday the newest backup is restored for real into a throw-away database (`dentalcrm_restore_test`).
- **Compared:** every table's row count and the number of files, against what was backed up.
- **Deleted afterwards:** the test database.
- **Your live data:** never touched.
- **Result:** shown in Settings → Backups.

## Warnings
On the **Today** page and in **Settings → Backups** (administrators only), you are warned when:
- there is no successful backup, or the last one is more than 26 hours old
- the last backup failed
- no restore test ran in the last week, or the last one failed

## ⚠️ The backup key
- It is stored in `.env` as `BACKUP_ENCRYPTION_KEY` (on the live server, in the hosting provider's secret settings).
- **Keep a second copy outside the server and this PC**, for example in a password manager and on paper in a safe place. If the server is lost and the key is lost with it, **the backups cannot be opened by anyone**.
- Never send the key by email or WhatsApp, and never put it in git.
- If you ever change the key, older backups still need the old one, so keep the old key until those backups have expired.

## Where backups are stored
- **On this PC (development):** in the Docker volume `backups`, separate from the database volume.
- **On the live server (step A11):** a separate private storage service at a different provider from the app (e.g. Backblaze B2, EU region), with its own access keys. A failure of the hosting company then doesn't take the backups with it.

## Commands
```
docker compose exec web python manage.py backup_now
docker compose exec web python manage.py test_restore
```
- `backup_now`: makes a backup immediately and verifies it.
- `test_restore`: restores the newest backup into the test database, compares it, and deletes the test database.

## Disaster recovery: step by step
For when the database or server is lost. Take your time; nothing here is rushed.
1. **Get a working CRM installation** (this PC with Docker, or a new hosting setup following A11) with an **empty** database, and the same `BACKUP_ENCRYPTION_KEY` in its settings.
2. **Make the backups reachable:**
   - on this PC they are already in the `backups` volume
   - for live, copy the backup folder from the backup storage into the backup location
3. **Register the backup.** Recreate the empty database structure (`python manage.py migrate`), then register the backup:
   ```
   docker compose exec web python manage.py shell -c "from apps.backups.models import BackupRun; BackupRun.objects.create(kind='manual', status='ok', folder='daily/20261025-023000-41')"
   ```
   Use the folder name you are restoring from. This prints nothing; the new record gets the next free number.
4. **Restore into a separate, empty database and folder.** The command refuses to overwrite the live database. Use the backup number that matches that folder: `1` is only an example (check the list in Settings → Backups).
   ```
   docker compose exec db createdb -U dentalcrm dentalcrm_restored
   docker compose exec web python manage.py restore_backup 1 --database dentalcrm_restored --media-dir /app/private_media_restored
   ```
5. **Switch over:**
   - point `DATABASE_URL` at `dentalcrm_restored` and `PRIVATE_MEDIA_ROOT` at the restored folder (or move the folder into place)
   - restart, then log in and check a few patients, preventivs and photos
6. **Run a fresh backup** (`backup_now`) once everything works.

**Expected time:** minutes for a clinic-sized database. Photos take longer the more there are.

## If the hosting company or storage fails
- **Hosting gone, backup storage fine:** set up new hosting (A11 runbook), then follow the disaster recovery above.
- **Backup storage gone, hosting fine:** nothing is lost. Point backups at a new storage location; the next nightly backup fills it.
- **Both gone:** a manual backup copied to a USB drive or another provider every month guards against this. Recommended for a medical practice.
