# Pilot — how a clinic tries Kartela for a month (Stage 4, written 2026-12-12)

The steps for the owner (and Claude) while 1–2 clinics use Kartela for free. Selling: `HOW_TO_SELL.md`.
Setting up a copy: `NEW_CLINIC.md`. What Claude builds: `PLAN_TO_SELL.md`.

## What the program already does for a pilot

| Tool | Where | What for |
|---|---|---|
| **Note to Kartela** | Menu, under your name (any user, any page) | Reception and doctors write what bothers them; the note keeps the page and goes by e-mail to the developer (`DEVELOPER_EMAIL`, needs `EMAIL_URL`). Also works on a paused copy. |
| **Notes to Kartela** | Settings (Owner) | Every note, with who and which page; tick it when handled. |
| **Usage** | Settings (Owner) | Week by week: new files, visits done, receipts, payments, logins, people; and each user's last login. An empty week = they still work on paper. |
| **Empty Excel list** | Settings → Data → Import patients | The columns in Albanian (emri, mbiemri, telefoni, …, detyrimi, monedha); the clinic fills it, you check, then import. |
| **What's new** | Menu, under your name | Changes in plain words. Add a line in `apps/core/whats_new.py` for every change a clinic will notice. |
| **"?" help** | Top of every page | One short help per section (`core.navigation.HELP`). A question that repeats becomes a better help text. |
| **System check** | Settings (Owner) | Backups, restore test and connections; e-mail at 08:00 when something is red. |

## Week 0 — before the first day (about 1 hour)

1. `manage.py new_clinic <name> --domain … --owner …` and the checklist it writes (`NEW_CLINIC.md`).
2. In Coolify for that copy: `DEVELOPER_EMAIL` (where notes arrive), `EMAIL_URL`, no paid-until date during the free month (add the copy to Settings → Kartela clinics).
3. Settings → Getting started: clinic details, logo, doctors (each with a code), lek price list, users
   (reception = Staff, owner of the clinic = Admin or Owner).
4. Their patients: send them the empty Excel list (or take their DentalSoft export), **Check the list**, fix the rows
   with problems, **Import**.
5. Print one receipt on their printer (80mm or A4).

## Week 1 — training at the clinic (1 hour)

- Reception: Klinika new patient → receipt; a returning patient; booking in the calendar; "Note to Kartela".
- Doctors: their calendar, the patient's file and tooth chart, their own money with their code.
- The clinic's owner: Finances, Doctors, Settings → Usage.
- Leave a printed one-page "how to" (the five how-to scripts in `docs/pitch/HOWTO_SQ.md`).

## Weeks 2–4 — every week (15 minutes)

1. Open **Settings → Usage**: are receipts and visits growing? Who never logs in?
2. Open **Settings → Notes to Kartela** (and the e-mails): sort each note into *fix* (send to Claude as a list),
   *explain* (answer, and make the "?" help clearer) or *later*.
3. Call the clinic's owner: what still happens on paper, and why?
4. After Claude's fixes: one line per change in `apps/core/whats_new.py`, redeploy DREAM first, the pilot a day later.

## End of the month — the decision

- Usage is steady (receipts most working days, reception and doctors log in) → sign the terms + data processing
  agreement (`docs/legal/`), first invoice, then its date on Settings → Kartela clinics (`OWNER_LIST.md` B).
- Usage is low → ask what stops them; one more free fortnight only with a clear fix list.
- They stop → they download everything (Settings → Data and exports), then the copy is removed.

## Pilot list (keep it here or in a sheet)

| Clinic | Contact | Demo | Free month from | Import done | Training | Decision |
|---|---|---|---|---|---|---|
| | | | | | | |
