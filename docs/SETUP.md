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
- **On the live server:** the admin is created once from two temporary hosting variables, `DJANGO_ADMIN_USERNAME` and `DJANGO_ADMIN_PASSWORD`, with `python manage.py ensure_admin`. Delete the variables afterwards. There is no default password.
- **Limitation of a shared login:** the history of changes shows *the shared account*, not which person made a change. Individual staff logins can be added later without redesigning anything.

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
