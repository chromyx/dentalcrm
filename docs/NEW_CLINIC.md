# Installing the CRM for another clinic (one copy per clinic)

**Decision 2026-10-26:** every clinic gets **its own copy**: its own Coolify project with its own database, Redis, storage buckets, backup bucket and backup key.
- **Privacy:** one clinic's patient data never sits next to another's.
- **Updates:** every copy runs the same code from `chromyx/dentalcrm` `main`.

## Choose where it runs
| Option | When | Cost for the clinic |
|---|---|---|
| **Own Hetzner server** (recommended for a clinic paying you) | Default; strongest separation | ≈ €7.20 / month (CX23 + backups) |
| Another Coolify **project** on an existing server | Small clinics, if the server has room (≈ 1 GB per clinic: a CX33 with 8 GB holds about 6) | Shared server cost |

## Start here: one command
```
docker compose exec web python manage.py new_clinic <short-name> --owner <login> --name "Their Clinic"
```
Without `--domain` the address is `<short-name>.kartela.al` (one wildcard DNS record `*.kartela.al` covers every
clinic, `KARTELA_RUNDOWN.md` §2); `--domain crm.theirclinic.al` for a clinic that wants its own. It writes `clinics/<short-name>.env` (every Coolify variable, with **new** keys made for this clinic; only the values
Hetzner, Cloudflare and Backblaze give are left as FILL-IN) and `clinics/<short-name>.md` (the checklist below with
their names filled in). `clinics/` is never committed; move the keys into the password manager.

**Demo site** (3.4, for showing Kartela): `new_clinic demo --domain demo.<your-domain> --demo` adds `DEMO_SITE=true`
and a `DEMO_PASSWORD` for the logins **pronari** (Owner), **recepsioni** (Admin) and **doktori** (a doctor). After the
first deploy run `python manage.py load_local_demo` in the container: a small made-up clinic on the Pro package, rebuilt
every night at 03:00. All steps, and how to run it on your PC: [DEMO.md](DEMO.md).

## Checklist (about an hour)
1. **Server:** Phases 1–2 of [DEPLOY.md](DEPLOY.md). Or, on an existing server, a **new Coolify project** named after the clinic.
2. **Storage:** a new R2 bucket (`<clinic>-private`) and a new B2 bucket (`<clinic>-backups`), each with **its own keys**. Never reuse another clinic's.
3. **Database and Redis:** new ones in that project (Phase 3).
4. **The CRM:** Phase 4, same repository and branch. Generate a **new** `DJANGO_SECRET_KEY` and a **new** `BACKUP_ENCRYPTION_KEY`, and give the backup key to the clinic owner.
5. **Domain:** `<short-name>.kartela.al` (nothing to do once `*.kartela.al` points to the server), or their own, Phase 5.
6. **First admin:** `ensure_admin` with the clinic owner's username. They then add their staff in **Settings → Users**.
7. **Branding in Settings** (no code changes needed):
   - clinic name, legal name, NIPT, address, contacts
   - logo and app icon
   - PDF colours
   - currency and validity
   - price list
8. **Developer credit:** stays as yours by default. To change it per copy, set the variables `DEVELOPER_NAME`, `DEVELOPER_PHONE`, `DEVELOPER_PHONE_DISPLAY` and `DEVELOPER_EMAIL` in Coolify.
9. **Their own integrations:** Meta and Google Calendar connected with **their** accounts, never yours.
10. **Phase 6 checks**, then hand over the password-manager entries (admin login, backup key) to the clinic owner.

## Things to agree with each clinic (write them down)
- **Who pays what:** server, domain, your support.
- **Support:** how they reach you (the credit at the bottom of every page), and response times.
- **Data protection:** a data processing agreement between you and the clinic, since you can reach their server. The clinic stays the owner of its data.
- **Updates:** when you deploy them (e.g. evenings), and that they're tested first.

## Updating every clinic
- **One change, every clinic:** a change merged into `main` reaches every clinic whose Coolify project has **Auto Deploy** on. Otherwise press **Redeploy** in each project.
- **Database changes** run by themselves on start.
- **Bigger changes:** update your own clinic first, wait a day, then the others.
