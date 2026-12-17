# Running the CRM on this PC

Everything runs inside **Docker**, so you don't install Python, PostgreSQL or anything else by hand.
Commands go in **PowerShell** (or the Terminal panel in the Claude app), inside the project folder `C:\Users\bergi\dentalcrm`.

## One-time setup

### 1. Install WSL (needed by Docker Desktop)
Docker Desktop runs on a Windows component called WSL. On this PC it is not fully installed yet.
1. Click Start, type **PowerShell**, right-click it → **Run as administrator**.
2. Run:
   ```
   wsl --install --no-distribution
   ```
3. **Restart the computer** when it finishes.

### 2. Start Docker Desktop
Open **Docker Desktop** from the Start menu. The first time, accept its terms and skip the sign-in (an account is not required).
Wait until the bottom-left corner shows **Engine running** (green).

### 3. Settings file
The file `.env` holds the local passwords and secret key. It has already been created with random values.
**Never share it or upload it.** It is excluded from git.
If it is ever missing, copy `.env.example` to `.env` and fill in the values (instructions are inside the file).

## Everyday use

| What | Command |
|---|---|
| Start the CRM | `docker compose up -d --build` |
| Open it | <http://localhost:8000> in your browser |
| Stop it | `docker compose down` (your data is kept) |
| See what it's doing (logs) | `docker compose logs -f web worker` (press Ctrl+C to leave) |
| Create the admin login (once) | `docker compose exec web python manage.py createsuperuser` |
| Run the automated tests | `docker compose exec web pytest` |

The first start downloads about 1 GB and takes a few minutes. Later starts take seconds.

## The login
Every page needs a login. Release 1 uses **one shared administrator account**.

| What | Command |
|---|---|
| Create the admin (once; it asks for a username and password, minimum 12 characters) | `docker compose exec web python manage.py createsuperuser` |
| Reset a forgotten password | `docker compose exec web python manage.py changepassword <username>` |
| Unlock after too many wrong passwords | `docker compose exec web python manage.py axes_reset` |

- **Lockout:** after 5 wrong passwords, that username is blocked **from that device or network** for 30 minutes. Other locations can still log in, so a stranger guessing passwords can't lock the clinic out.
- **Automatic logout:** after 8 hours without activity, or when the browser is closed.
- **Change the password:** use the link in the CRM. Everyone sharing the login then needs the new one.
- **Forgotten password (2026-12-17):** (1) the Owner opens Settings → Users → the person → **Set a new password** and
  tells them the new one; works without e-mail, never on an Owner's account, written in the history without the
  password, and lifts a wrong-password lock. (2) **Forgot password?** on the login page e-mails a one-time link that
  works for 1 hour, only to a **confirmed** e-mail and only once `EMAIL_URL` is set; at most 3 requests an hour per
  address and 10 per device, and the page answers the same whether or not the address exists. (3) An Owner with no
  confirmed e-mail: the `changepassword` command above, on the server.
- **Confirming an e-mail:** adding a person or changing their e-mail sends a confirmation link (valid 3 days). Settings
  → Users shows *confirmed* / *not confirmed*; **Send a confirmation link** sends it again; anyone can also send it to
  themselves from **Change password**. A changed e-mail must be confirmed again.
- **On the live server:** the admin is created once from two temporary hosting variables, `DJANGO_ADMIN_USERNAME` and `DJANGO_ADMIN_PASSWORD`, with `python manage.py ensure_admin`. Delete the variables afterwards. There is no default password.
- **Limitation of a shared login:** the history of changes shows *the shared account*, not which person made a change. Individual staff logins can be added later without redesigning anything.

## Language and phone app
- **EN / IT** buttons are at the bottom of the menu and on the login page. The choice is remembered by the browser.
- **Install on a phone:**
  - Android (Chrome): open the CRM, tap ⋮, then **Add to Home screen**.
  - iPhone (Safari): tap Share, then **Add to Home Screen**.
  - It opens full-screen like an app. Nothing is stored offline, so patient data stays on the server.
  - This works on the live server (HTTPS). On the PC version only this computer can reach it.
- **Translations** are kept in `locale/it/translations.py`. After adding texts in the code, run:
  ```
  docker compose exec web python manage.py makemessages -l it -l sq --ignore=.venv --ignore=dentalcrm
  docker compose exec web python locale/it/translations.py
  docker compose exec web python locale/sq/translations.py
  ```
  The second command lists any text still missing an Italian version. Albanian (`locale/sq/translations.py`, since
  2026-12-09) covers Klinika, its receipts, the menu and the login page; everything else shows in English until added.
- **Placeholder app icons** are generated by `python manage.py make_app_icons` and get replaced with the real logo later.

## History, archiving and sample data
- **Settings → History of changes** lists every change, login and logout, newest first. It can be filtered by action, record type, date and name. Entries can't be edited or deleted.
- **Archiving:** records are archived, not deleted. They disappear from lists, but they and everything linked to them stay in the database and can be restored.
- **Sample data:** to try the CRM with demo leads and patients (all labelled SAMPLE), run `docker compose exec web python manage.py load_sample_data`. Before entering real patients, remove them all with:
  ```
  docker compose exec web python manage.py purge_sample_data --yes
  ```
  Without `--yes` it only shows what would be deleted. Real records are never touched, and every deletion is recorded in the history.

## Backups
- **Automatic:** backups run every night, are encrypted and checked, and a restore is tested every Sunday. The full guide, including disaster recovery, is in [BACKUPS.md](BACKUPS.md).
- **The backup key** (`BACKUP_ENCRYPTION_KEY` in `.env`) was created for this PC. **Copy it to a password manager now.** Without it, backups can't be opened.

## What is running
| Container | Job |
|---|---|
| `web` | The CRM website (port 8000, reachable only from this PC) |
| `worker` | Background jobs: reminders, sync, backups, scheduled tasks |
| `db` | PostgreSQL database. Data lives in the Docker volume `pgdata`. |
| `redis` | Queue that hands jobs from the website to the worker |

## System check
<http://localhost:8000/system-check/> shows whether the database, job queue, background worker and PDF engine are working.
It also has a link to a test PDF with Italian accents, Albanian letters and € / ALL amounts.
On the live server this page is visible only to logged-in administrators.

## For developers
- **Dependencies:** `requirements.in` lists what we use. `requirements.lock` pins exact versions. To regenerate the lock after changing `requirements.in`:
  ```
  docker run --rm -v "${PWD}:/src" -w /src python:3.13-slim-bookworm sh -c "pip install -q -r requirements.in && pip freeze > requirements.lock"
  ```
- Settings live in `config/settings/`: `dev`, `test` and `prod`. Secrets always come from `.env` or the hosting provider.
- New database changes: `docker compose exec web python manage.py makemigrations`.
