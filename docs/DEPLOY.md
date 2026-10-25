# Going live: Hetzner + Coolify, step by step

**Decision of 2026-10-25:** self-host on one Hetzner server managed by Coolify, instead of Render (~$61/month).

**Who does what:**
- **You:** create the accounts, pay, and type the secrets into the dashboards. Secrets never go into chat or email.
- **Claude:** prepares and checks everything else, and guides you screen by screen.

**Rule (spec §26):** enter real patients only after step 9 passes.

## What you will have
| Part | Where | Approx. cost |
|---|---|---|
| Server: CRM website + background worker + PostgreSQL 17 + Redis, managed by Coolify | Hetzner Cloud, **Germany** (Falkenstein or Nuremberg) | ~€5–8 / month |
| Whole-server backup (Hetzner "Backups" add-on) | Hetzner | +20% of the server price, ~€1–1.60 |
| Private files: photos, X-rays, PDFs | Cloudflare R2, EU jurisdiction | ~€0 for the first year (10 GB free) |
| Encrypted backups, at a **different** company | Backblaze B2, EU Central | ~€0–5 / month |
| Domain, e.g. `crm.dreamdentalclinic.com` | your registrar | free if you own the domain |
| **Total** | | **≈ €7–15 / month** |

Prices change; check them when you sign up. The full calculation is in [COSTS.md](COSTS.md).

> **Note:** Hetzner Cloud has **no Frankfurt** location. Its German data centres are **Falkenstein (fsn1)** and **Nuremberg (nbg1)**. Both are in the EU and fine for patient data.

## 0. Before you start
- **GitHub:** make the repository **private**, then merge `develop` into `main`. The server deploys from `main`.
- **Password manager:** have one ready (Bitwarden / 1Password).
- **SSH key on your PC:** in PowerShell run `ssh-keygen -t ed25519`, and press Enter for the defaults. Choose a passphrase.

## 1. Private file storage: Cloudflare R2 (unchanged)
1. Cloudflare → **R2** → **Create bucket** `ddc-private`, location **EU jurisdiction**, public access **off**.
2. **Manage API tokens → Create token:**
   - permission: **Object Read & Write**
   - scope: **only `ddc-private`**
3. Into your password manager:
   - Access Key ID
   - Secret Access Key
   - the S3 endpoint `https://<account-id>.eu.r2.cloudflarestorage.com`

## 2. Backup storage: Backblaze B2 (unchanged)
1. Backblaze account, region **EU Central** → **Create bucket** `ddc-backups`, set to **Private**.
2. Turn on the bucket's **default encryption** (SSE-B2). It is an extra layer: the CRM already encrypts every backup itself.
3. **Application Keys → Add key:**
   - access: **only `ddc-backups`**
   - permission: **Read and Write**
4. Into your password manager:
   - keyID
   - applicationKey
   - endpoint, e.g. `https://s3.eu-central-003.backblazeb2.com`
   - region, e.g. `eu-central-003`

## 3. The server: Hetzner
1. Hetzner Cloud Console → **New project** → **Add server**:
   - **Location:** Falkenstein or Nuremberg
   - **Image:** Ubuntu 24.04
   - **Type:** shared vCPU, **4 GB RAM** at least (e.g. CX22). 8 GB (e.g. CX32) is more comfortable; resizing later is two clicks, but the disk can only grow, never shrink.
   - **SSH key:** paste the content of `C:\Users\<you>\.ssh\id_ed25519.pub`
   - **Backups:** ✔ on
2. **Firewall** (Hetzner → Firewalls → create, then apply it to the server). Inbound:
   - **22** (SSH): **only your own IP address**
   - **80** and **443** (web): everyone
   - **8000** (Coolify's first-time dashboard): **only your IP**, and **remove this rule after step 5**
3. Note the server's IPv4 address.

## 4. Install Coolify
From PowerShell on your PC:
```
ssh root@YOUR_SERVER_IP
```
Then on the server:
```
apt update && apt upgrade -y
apt install -y unattended-upgrades && dpkg-reconfigure -f noninteractive unattended-upgrades
curl -fsSL https://cdn.coollabs.io/coolify/install.sh | bash
```
- The first two lines update Ubuntu and switch on automatic security updates.
- The last line is Coolify's official installer. It installs Docker and Coolify, and ends by printing the dashboard address `http://YOUR_SERVER_IP:8000`.

## 5. Coolify's own address and account
1. Open `http://YOUR_SERVER_IP:8000`. **Immediately** create the admin account (the first visitor becomes the owner), with a long password and **2-factor authentication** (Profile → 2FA).
2. At your domain registrar, add **A** records pointing to the server IP:
   - `crm.yourdomain.com` (the CRM)
   - `coolify.yourdomain.com` (the dashboard)
3. Coolify → **Settings → Instance's domain:** `https://coolify.yourdomain.com`. From now on use that address.
4. **Remove the port-8000 rule** from the Hetzner firewall.

## 6. Database and Redis (on the same server, private)
In Coolify: **Projects → New project** `dentalcrm` → environment `production`.

**PostgreSQL:**
1. **+ New resource → Database → PostgreSQL** → version **17**, name `dentalcrm-db`.
2. Leave **"Make it publicly available" OFF.** The database is then reachable only from inside the server.
3. **Start** it, and copy the **Postgres URL (internal)**. It looks like `postgres://postgres:<password>@<long-id>:5432/postgres`.

**Redis:**
1. **+ New resource → Database → Redis**, name `dentalcrm-queue`, **not** public. Start it.
2. Copy the **Redis URL (internal)**, e.g. `redis://default:<password>@<long-id>:6379/0`.

The internal addresses use Coolify's private Docker network. Nothing outside the server can reach them.

## 7. The CRM
1. **+ New resource → Private repository (with GitHub App)**:
   - connect GitHub and allow access to `chromyx/dentalcrm` only
   - branch **main**
   - **Build pack: Docker Compose**, file **`/docker-compose.prod.yml`**
2. In the resource's settings, enable **"Connect To Predefined Network"**, so the CRM can reach the database and Redis.
3. **Domains:**
   - for the **web** service, enter `https://crm.yourdomain.com:8000`. The `:8000` tells Coolify which container port to send traffic to; visitors use normal HTTPS on 443.
   - the **worker** gets no domain.
4. **Environment Variables:** Coolify lists every variable from the compose file. Fill them in, and tick **"Is secret / Is literal"** for the secrets:

| Variable | Value |
|---|---|
| `DJANGO_SECRET_KEY` | a long random string (make one as shown below) |
| `DJANGO_ALLOWED_HOSTS` | `crm.yourdomain.com` |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | `https://crm.yourdomain.com` |
| `DJANGO_ADMIN_URL` | something hard to guess ending in `/`, e.g. `office-7f3k2/` |
| `DATABASE_URL` | the **internal** Postgres URL from step 6. Change the last part `/postgres` to `/dentalcrm` (see 5 below). |
| `REDIS_URL` | the **internal** Redis URL from step 6 |
| `PRIVATE_STORAGE_BUCKET` / `_ENDPOINT_URL` / `_ACCESS_KEY_ID` / `_SECRET_ACCESS_KEY` | from step 1 |
| `BACKUP_STORAGE_BUCKET` / `_ENDPOINT_URL` / `_REGION` / `_ACCESS_KEY_ID` / `_SECRET_ACCESS_KEY` | from step 2 |
| `BACKUP_ENCRYPTION_KEY` | a **new** backup key (below). **Store it in your password manager.** |
| `SENTRY_DSN` | leave empty |

   Make the secret key and the backup key on your PC:
   ```
   docker compose exec web python -c "import secrets; print(secrets.token_urlsafe(50))"
   docker compose exec web python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
   ```
5. **Create the CRM's own database.** Open the PostgreSQL resource → **Terminal**, then run:
   ```
   psql -U postgres -c "CREATE DATABASE dentalcrm;"
   ```
6. **Deploy.** The first build takes a few minutes. Coolify then:
   - builds the image
   - runs the database migrations
   - starts the website and the worker
   - **requests the HTTPS certificate automatically** (Let's Encrypt via Coolify's proxy, renewed automatically)
7. When the web service shows **healthy**, open `https://crm.yourdomain.com`.

**Redis and the job queue.** Nothing changes in the code. The CRM reads `REDIS_URL`, and the web service and the worker both use it, so the worker picks up nightly backups, reminders and expiry by itself.

## 8. The administrator login
In Coolify → the CRM resource → **Terminal** (choose the **web** container), run (with your own username and a long password):
```
DJANGO_ADMIN_USERNAME=clinic DJANGO_ADMIN_PASSWORD='a long passphrase you choose' python manage.py ensure_admin
```
Store the password in your password manager.

## 9. Check before real patients (all must pass)
1. Log in, then **Settings**: clinic details, logo, PDF colours, exchange rate, price list.
2. **Settings → System check:** everything **OK**.
3. **Test preventiv** for a test person: preview it, mark it as sent, open it on your phone, and **Share** it to yourself on WhatsApp.
4. **Profile photo** from your phone camera. Then check in Cloudflare that it appeared in `ddc-private`.
5. **Settings → Backups → Back up now**, then **Test a restore now**. Both must be **OK**, and Backblaze must show the backup in `ddc-backups`.
6. **Log out**, open `https://crm.yourdomain.com/settings/`, and check that it asks for the login.
7. **Archive** the test person and the test preventiv.
8. **Install on your phone** (Chrome ⋮ → Add to Home screen / Safari Share → Add to Home Screen).
9. **Free uptime alert:** add `https://crm.yourdomain.com/health/` in UptimeRobot.

## Backups on this setup: what changes
| Layer | What | When | Where |
|---|---|---|---|
| **1. The CRM's own backups (main)** | Database dump + all private files, **encrypted with your key**, checked straight away | Every night 02:30; monthly on the 1st | Backblaze B2 (another company) |
| **2. Weekly restore test** | The newest backup really restored into a throw-away database, and every table and file compared | Sundays 04:30 | On the same server; the test database is deleted afterwards |
| **3. Hetzner server backup** | A copy of the whole server (Coolify, settings, database volume) | Daily, 7 kept | Hetzner |
| *(optional)* Coolify's database backup | Extra database dump | Your choice | Can point to B2 too; **not** encrypted with your key |

**What's different from Render:**
- **The database runs on your own server,** so layer 1 is no longer an *extra*: it is the **main** protection, together with layer 3.
- **The restore test now works without changes:** Coolify's PostgreSQL user (`postgres`) may create and delete the throw-away test database. `RESTORE_TEST_ADMIN_DATABASE=postgres` is already the default.
- **The weekly restore test uses the server's spare memory and disk for a few minutes.** That's fine at this size; it runs at night.

**If the whole server is lost:**
1. Create a new Hetzner server, or restore the Hetzner backup and skip to 5.
2. Repeat steps 4–7.
3. Copy the backup folder from B2 and register it.
4. Restore (from [BACKUPS.md](BACKUPS.md), with `--into-private-storage` only if R2 was also lost).
5. Check, then point DNS at the new server IP.

## Your jobs as the server owner (a few minutes a month)
- **Ubuntu** security updates install automatically. Reboot from the Hetzner console when Ubuntu asks (rarely).
- **Coolify:** update from its dashboard when it offers (Settings → Update), after reading the release note.
- **Each month:** glance at Settings → Backups (all green), and check that the UptimeRobot alerts work.
- **Keep three things in your password manager:** the server's SSH key passphrase, the Coolify login, and the backup key.

## Updates to the CRM
- **How an update goes live:** Claude makes changes on `develop`, and you merge into `main`. Coolify can redeploy automatically on every push to `main` (Webhook / "Auto Deploy"), or you press **Redeploy**. Database changes run on start.
- **If an update misbehaves:** Coolify → the resource → **Deployments** → redeploy the previous one.

## Later decisions
- **HSTS preload:** decide after a few weeks live; it's hard to undo.
- **Error alerts (Sentry):** free plan, EU region. Patient data is stripped before sending.
