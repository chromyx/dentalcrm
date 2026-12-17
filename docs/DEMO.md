# The Kartela demo

A copy of Kartela that looks like a real clinic: the same program, menus and screens a paying clinic gets (Pro
package), with a small made-up clinic inside. You show it to clinics. **Never show DREAM's real patients.**

## What is inside

One command (`load_local_demo`) builds it. Every date counts from today, so the demo never looks old.

- **Klinika Dentare Demo**, in Albanian first (the EN / IT / SQ buttons still switch), on the Pro package: Klinika, Today,
  Leads, Patients, Preventivi, Finances, Calendar, Campaigns, Settings.
- **3 doctors** (made up): Dr. Arta Leka, Dr. Ilir Basha, Dr. Elona Prifti.
- **22 patients** with Albanian names, paying in lek. 5 of them still owe money, and 2 Italians pay in euro (Giulia came
  from a Meta ad and has an X-ray in Documents). Eni Leka wears braces and has an orthodontic chart.
- **Today:** 4 appointments on Klinika, 1 visit waiting for its price, check-ups and "pays the rest" reminders that are due.
- **The calendar** for this week, **receipts** for every paid visit, a **clinical note** on each visit (Arjola Hoxha
  and Erion Çela also have a note on each treatment), **Finances** and **Finances → Doctors** with real numbers.
- **4 leads** from an Italian Meta campaign (one came in today, one has a sent preventiv), and the campaign's cost
  for the last month on **Campaigns**.
- The price list is the standard one. Local patients see it in lek.

Every patient is marked **SAMPLE** (the small yellow label). `purge_sample_data --yes` removes them all, receipts too.
The doctors, the logins and the clinic name stay.

## The logins to give a clinic

| Login | Role | What they see |
|---|---|---|
| `recepsioni` | Admin (reception) | Everything a clinic's reception or manager uses. **Give this one first.** |
| `doktori` | Doctor (Dr. Arta Leka) | What a doctor or assistant sees: Klinika, patients, calendar, their own money. |
| `pronari` | Owner | Everything, also Settings → Users and backups. Use it yourself; give it only to a clinic owner who asks. |

**Passwords:** on the server, all three use the password in `DEMO_PASSWORD` (Coolify → the demo project →
Environment Variables; it is in your password manager). On your PC, the command prints a new password for each login
the first time it runs. Write them in your password manager. They are not saved anywhere else.

Dr. Arta Leka's **code** for Finances → My money (shown when you log in as `doktori`) is printed the same way, the
first time only.

## Show it on your PC (no internet needed)

Use a **separate folder** so the demo never mixes with your other copies. Do this once:

1. Open **PowerShell** (Start → type `PowerShell` → Enter).
2. Copy the program into a new folder:
   ```powershell
   git clone https://github.com/chromyx/dentalcrm C:\Users\bergi\Desktop\KartelaDemo
   ```
3. Open that folder and copy `.env.example` to `.env`. Fill in the values as `SETUP.md` says, then add these three
   lines at the bottom:
   ```
   COMPOSE_PROJECT_NAME=kartela-demo
   DEMO_SITE=true
   DEMO_PASSWORD=<a password of your own, 12 letters or more>
   ```
4. Start **Docker Desktop**. If another Kartela copy is running, stop it first in its own folder (`docker compose down`):
   only one copy can use the address `localhost:8000`.
5. In PowerShell:
   ```powershell
   cd C:\Users\bergi\Desktop\KartelaDemo
   ```
   ```powershell
   docker compose up -d --build
   ```
   ```powershell
   docker compose exec web python manage.py load_local_demo
   ```
6. Open <http://localhost:8000> and log in as `recepsioni` with your `DEMO_PASSWORD`.

**Next times:** start Docker Desktop, then in PowerShell `cd C:\Users\bergi\Desktop\KartelaDemo` and
`docker compose up -d`. To make it fresh again (today's appointments for today):
```powershell
docker compose exec web python manage.py load_local_demo --reset
```

On your PC a thin yellow strip at the top says it is a local test copy. The server copy has no strip.

## Show it on the server (`demo.kartela.al`)

The demo is its own Coolify project, apart from DREAM, with its own database. Do this once:

1. Make its keys: `python manage.py new_clinic demo --domain demo.kartela.al --demo` (`NEW_CLINIC.md`). It writes
   `clinics/demo.env` with `DEMO_SITE=true` and a new `DEMO_PASSWORD`. Put that password in your password manager.
2. In Coolify, make a new project **kartela-demo** the way `NEW_CLINIC.md` describes, and paste in every line of
   `clinics/demo.env`. Until the domain arrives, use `demo.2.28.204.105.sslip.io`.
3. Press **Deploy**. When it says healthy, open the project's **Terminal** (web container) and run:
   ```
   python manage.py load_local_demo
   ```
4. Open the demo's address and log in as `recepsioni`.

## How it resets every night

With `DEMO_SITE=true` the worker rebuilds the demo **every night at 03:00** (`load_local_demo --reset`):

- every patient is removed and made again, including anything a visitor typed in, so each morning starts clean with
  today's appointments for today;
- the three logins get `DEMO_PASSWORD` back and are switched on again, so a visitor cannot lock you out;
- logins locked after 5 wrong passwords are unlocked;
- the clinic name, Pro package and doctors are set again.

A visitor's changes to the price list, Settings or users other than these three stay until you change them back.

## Never

- Never run `load_local_demo` on DREAM or on any clinic's live copy. It refuses a live clinic and any copy on your PC
  that has real patients.
- Never set `DEMO_SITE=true` on a real clinic: the nightly reset would delete its patients.
- Never put real patients' names, photos or phone numbers into the demo, not even for a moment.
- Don't run the tests (`pytest`) in the demo folder: `DEMO_SITE=true` turns the pages to Albanian and some tests expect
  English. Run them in your usual copy.
