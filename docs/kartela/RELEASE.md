# Release `5bda2e9` → `def9cde` · rehearsed 19 Dec 2026 (Claude, made-up data)

**Rehearsal** (throwaway copy, `load_local_demo` on `5bda2e9`, 85 tables, 788 rows): update to `def9cde` applied
`accounts 0004_privileges`, `core 0033_support_visits`, `core 0034_clinic_last_health`, `finance 0024_opening_credit`
in seconds. Money received (133,400 lek + €600), still to pay (25,200 lek) and every menu page + 26 patient files:
identical before, after and after rollback. The Admin kept merge / refunds / schedule; Staff got none.
New rows only: the new tables, 13 permissions, 2 content types, an empty lab-mailbox settings row.

## Steps for each clinic (DREAM, duka, then the operator panel)
1. Coolify → the clinic → **Redeploy** (it backs nothing up by itself: DREAM's nightly backup is from 01:30 UTC; for
   a daytime release press Settings → Backups → Back up now first and wait for OK).
2. Wait for "Running (healthy)". Open the site: Klinika, a patient file, Finances, Settings → Users (the Admin keeps
   "Merge", "Refunds", "Schedule"; nobody but the Owner has "Exports" / "Corrections").
3. Operator panel (Claude): dump its db, retag the web image to `kartela-operator:<sha>`, change `image:` and
   `SOURCE_COMMIT` in `/opt/kartela-operator/compose.yaml`, `docker compose up -d panel`. Kartela clinics → each card
   shows a Health line and a Support button.

## Rollback (only if something is wrong)
With the new code: `python manage.py migrate finance 0023 && python manage.py migrate core 0032 && python manage.py
migrate accounts 0003`, then Redeploy the old commit. **Not after an import with opening credits** (rows with status
"opening" would stay unknown to the old code): restore the morning backup instead.
