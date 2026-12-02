# Backups and restoring (spec §22)

## What is backed up, and when
| What | When | Kept |
|---|---|---|
| **Daily backup**: the whole database and all private files (photos, X-rays, PDFs, logo) | Every night at 02:30 | 14 days |
| **Monthly backup** | The 1st of each month at 03:30 | 12 months |
| **Restore test**: the newest backup is restored into a separate test database and compared | Every Sunday at 04:30 | History kept |
| Manual backup ("Back up now" in Settings → Backups, or the command below) | When you choose | 14 days |

Times are clinic time (Europe/Tirane). The jobs run by themselves in the background worker.

## How a backup is made (incremental since step A10b)
1. **Database:** `pg_dump` takes a full, consistent snapshot, even while people are working. It is small (well under 1 GB even after years), so a **full copy every night** is simplest and safest: each night can be restored on its own.
2. **Files: only what's new.** Every private file (photo, X-ray, PDF, logo) is identified by a fingerprint of its content (SHA-256).
   - **A new or changed file** is encrypted and stored **once** in the backup storage (`objects/…`).
   - **A file already stored** is never uploaded again, even if it appears in 42 kept backups.
   - **Unchanged files** are recognised by size and date without being read again.
3. **File list:** each backup also stores an encrypted list of which file had which content that night, so **any kept night can be restored exactly**, even if the database is lost.
4. **Encryption:** everything is encrypted with **your backup key** (AES + an integrity check). A damaged or tampered file is detected.
5. **Verification:** the database dump is decrypted again straight away and checked, and the backup's own three files are checked by size. A failed photo upload stops the backup with an error; each photo copy is then fully checked against its fingerprint by the weekly restore test. Only then is the backup marked **OK**.
6. **Retention:** daily backups are kept 14 days and monthly backups 12 months. **File copies that no kept backup needs any more are deleted automatically.**

**Why this matters (COSTS.md):** at 50 patients a month, copying all photos every night would grow to about 1 TB of backups in a year. Now backups stay about the size of the photo collection itself.

A small `manifest.json` next to each backup holds only counts, sizes and fingerprints, never patient data or file names.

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
- **On the live server (Hetzner + Coolify):** Backblaze B2 (EU Central), a different company from the server, with its own access keys. A failure of the hosting company then doesn't take the backups with it.

## Commands
```
docker compose exec web python manage.py backup_now
docker compose exec web python manage.py test_restore
```
- `backup_now`: makes a backup immediately and verifies it.
- `test_restore`: restores the newest backup into the test database, compares it, and deletes the test database.

## Disaster recovery: step by step
For when the database or server is lost. Take your time; nothing here is rushed.
1. **Get a working CRM installation** with an **empty** database and the same `BACKUP_ENCRYPTION_KEY`: this PC with Docker, or a new server following DEPLOY.md Phases 1–5 (run the commands below in Coolify's Terminal of the web container, without `docker compose exec web`).
2. **Find the backup folder** to restore, in the backup storage (B2 → `ddc-backups` → `daily/…` or `monthly/…`), e.g. `daily/20261025-023000-41`. The newest is usually right. The database with the list of backups isn't needed: the folder is enough.
3. **Restore into a separate, empty database.** The command refuses to overwrite the live database.
   ```
   docker compose exec db createdb -U dentalcrm dentalcrm_restored
   docker compose exec web python manage.py restore_backup --folder daily/20261025-023000-41 --database dentalcrm_restored --media-dir /app/private_media_restored
   ```
   Every file is checked against its fingerprint while restoring. If the private file storage (R2) was lost too, add `--into-private-storage` to put the files back there.
4. **Switch over:** point `DATABASE_URL` at `dentalcrm_restored` and restart. Log in and check a few patients, preventivs and photos.
5. **Run a fresh backup** (`backup_now`) once everything works.

**Expected time:** minutes for the database. Photos take longer the more there are.

## If a backup fails with "403 Forbidden"
The backup storage (Backblaze B2) refused a request. Settings → Backups shows the reason with a short hint.
- **Most likely: a daily free limit.** B2's free plan allows 2,500 "Class B" requests a day (checking or downloading a file; it resets at 01:00 Tirana time, midnight UTC). Since 2026-12-02 a backup makes only 3 of these, however many photos are new, but the **Sunday restore test downloads every stored photo**: one request per photo. Once there are more than ~2,400 photos it needs a higher cap.
  **Fix:** Backblaze → **Caps & Alerts** → set the **Class B Transactions** daily cap to e.g. **$1** (a payment method must be on the account). The real cost is tiny: $0.004 per 10,000 requests, so a few cents a month. Then press **Back up now** and **Test a restore now**.
- **Otherwise: the application key.** If Caps & Alerts shows no cap reached, check in Backblaze → Application Keys that the key still exists and is for `ddc-backups` with Read and Write, and that `BACKUP_STORAGE_ACCESS_KEY_ID` / `BACKUP_STORAGE_SECRET_ACCESS_KEY` in Coolify match it. Redeploy after changing them.
- A failed backup loses nothing: photo copies already made are kept and not uploaded again; the next backup continues from there.

## If the hosting company or storage fails
- **Hosting gone, backup storage fine:** set up new hosting (DEPLOY.md), then follow the disaster recovery above.
- **Backup storage gone, hosting fine:** nothing is lost. Point backups at a new storage location; the next nightly backup fills it.
- **Both gone:** a manual backup copied to a USB drive or another provider every month guards against this. Recommended for a medical practice.
