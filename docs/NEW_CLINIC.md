# Installing the CRM for another clinic (one copy per clinic)

> **Replaced on 2026-12-11:** clinics now share one Kartela system, each clinic in its own database schema
> ([`PLAN_KARTELA.md`](PLAN_KARTELA.md)). This page stays for a clinic that buys a **dedicated server** as an extra.

**Decision 2026-10-26:** every clinic gets **its own copy**: its own Coolify project with its own database, Redis, storage buckets, backup bucket and backup key.
- **Privacy:** one clinic's patient data never sits next to another's.
- **Updates:** every copy runs the same code from `chromyx/dentalcrm` `main`.

## Choose where it runs
| Option | When | Cost for the clinic |
|---|---|---|
| **Own Hetzner server** (recommended for a clinic paying you) | Default; strongest separation | ≈ €6–9 / month |
| Another Coolify **project** on an existing server | Small clinics, if the server has room (8 GB RAM for 2–3 clinics) | Shared server cost |

## Checklist (about an hour)
1. **Server:** Phases 1–2 of [DEPLOY.md](DEPLOY.md). Or, on an existing server, a **new Coolify project** named after the clinic.
2. **Storage:** a new R2 bucket (`<clinic>-private`) and a new B2 bucket (`<clinic>-backups`), each with **its own keys**. Never reuse another clinic's.
3. **Database and Redis:** new ones in that project (Phase 3).
4. **The CRM:** Phase 4, same repository and branch. Generate a **new** `DJANGO_SECRET_KEY` and a **new** `BACKUP_ENCRYPTION_KEY`, and give the backup key to the clinic owner.
5. **Domain:** their own (`crm.theirclinic.com`), Phase 5.
6. **First admin:** `ensure_admin` with the clinic owner's username. They then add their staff in **Settings → Users**.
6b. **A clean start (since KT2, 2026-12-11):** a new install has **no DREAM data**: no doctors, no price list, no
   texts, no Meta groups, no warranty PDF, no clinic name. Defaults are local: Albania (+355), lek, the
   international part (Leads, Campaigns, Meta) off, preventiv prefix `P`, receipt prefix `K`. The clinic follows
   **Settings → Getting started**. On an empty price list, **Start with a list of common treatments** adds ~40
   treatments in Albanian, English and Italian **without prices**, plus an Albanian consent form to edit.
   Never run `seed_dream` on another clinic: it is DREAM's own setup, for test copies only.
7. **Branding in Settings** (no code changes needed):
   - clinic name, legal name, NIPT, address, contacts
   - logo and app icon
   - PDF colours
   - currency and validity
   - price list
8. **Kartela support card** (bottom right of every page, since KT1): shows "Kartela" with the support phone and
   e-mail from the variables `DEVELOPER_PHONE`, `DEVELOPER_PHONE_DISPLAY` and `DEVELOPER_EMAIL` in Coolify.
8b. **Roles (since KT3):** each login has a role, Owner / Admin / Staff (Settings → Users). Logins made there never
   open Django's technical admin site: only platform people (`ensure_admin`, `createsuperuser`: us) do.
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
