# Going live: Hetzner server + Coolify, step by step

**Decision (2026-10-26):** one Hetzner server in **Nuremberg (Germany)**, managed with **Coolify**.
- **Why not Render:** too expensive (~$61/month).
- **Why not Railway:** it closed new signups after its security incidents.
- **What this gives us:**
  - patient data stays in the EU on a server only the clinic controls
  - no lock-in to a platform
  - plenty of space at about **€11–24 a month** (see COSTS.md)

**Who does what:**
- **You:** buy the server, create accounts, and type passwords and keys into the dashboards. Never put them in chat or email.
- **Claude:** prepares everything else, checks each step with you, and guides you screen by screen.

**Rule:** real patients go in only after **Phase 6** passes.

## The plan in phases
| Phase | What | About |
|---|---|---|
| 0 | Accounts and preparation | 20 min |
| 1 | Buy and secure the server | 15 min |
| 2 | Install Coolify | 10 min |
| 3 | Database and Redis (private) | 10 min |
| 4 | The CRM from GitHub, with its variables | 25 min |
| 5 | Domain and HTTPS | 10 min, plus DNS waiting time |
| 6 | First login, checks, backups | 20 min |
| 7 | Connect Meta and Google Calendar to the live address | 10 min |

## What runs where
| Part | Where |
|---|---|
| CRM website + background worker (the `docker-compose.prod.yml` in this repository) | Hetzner server, in Coolify |
| PostgreSQL 17 (all text and data) | Same server, a private Coolify database |
| Redis (the job queue between website and worker) | Same server, private |
| Photos, X-rays, PDFs | Cloudflare R2, EU jurisdiction |
| Encrypted backups | Backblaze B2, EU Central (a **different company**) |
| HTTPS certificate | Let's Encrypt, automatic through Coolify |

---

## Phase 0: Accounts and preparation
1. **GitHub:** `chromyx/dentalcrm` is private, and `main` holds the tested version. Claude merges into `main` only after the tests pass.
2. **Password manager** (Bitwarden or 1Password), for every password and key below.
3. **Hetzner Cloud account:** console.hetzner.cloud. Turn on **2-factor authentication**.
4. **Cloudflare R2: private file storage**
   1. Cloudflare → **R2** → **Create bucket** `ddc-private`, location **EU jurisdiction**, public access **off**.
   2. **Manage API tokens → Create token:** permission **Object Read & Write**, only for `ddc-private`.
   3. Into the password manager:
      - Access Key ID
      - Secret Access Key
      - endpoint `https://<account-id>.eu.r2.cloudflarestorage.com`
5. **Backblaze B2: backups at a different company**
   1. Region **EU Central** → **Create bucket** `ddc-backups`, **Private**, default encryption **on**.
   2. **Application Keys → Add key:** only `ddc-backups`, **Read and Write**.
   3. Into the password manager:
      - keyID
      - applicationKey
      - endpoint, e.g. `https://s3.eu-central-003.backblazeb2.com`
      - region, e.g. `eu-central-003`
6. **Domain:** decide the address, e.g. `crm.yourdomain.com`. You need access to its DNS settings at your registrar or Cloudflare.
7. **SSH key on your PC:** in PowerShell run this, then press Enter for the defaults and choose a passphrase:
   ```
   ssh-keygen -t ed25519
   ```

## Phase 1: Buy and secure the server
1. Hetzner Cloud Console → **New project** "Dream Dental" → **Add server**:
   - **Location:** **Nuremberg** (nbg1).
   - **Image:** **Ubuntu 24.04**.
   - **Type:** shared vCPU, **2 vCPU / 4 GB RAM / 40 GB** (named **CX22**; Hetzner may show its successor, e.g. CX23). About €6 a month. **Not CPX22** (€19.49, what DREAM got by mistake); for 8 GB take **CX33** (€8.99).
     - **Why:** 4 GB is the comfortable minimum for Coolify + PostgreSQL + the PDF engine + the worker.
     - **Resizing** to 8 GB later takes two clicks, but the disk can only grow, never shrink.
   - **Networking:** public IPv4 **on** (Coolify and Let's Encrypt need it).
   - **SSH key:** paste the content of `C:\Users\<you>\.ssh\id_ed25519.pub`.
   - **Backups:** **on**. This is a whole-server copy, +20% of the server price (€1.20 on a CX23).
   - **Name:** `dentalcrm`.
2. **Firewall** (Hetzner → Firewalls → Create, then apply it to the server). Inbound rules:
   - **22** (SSH): **only your own IP address**.
   - **80** and **443** (web): everyone.
   - **8000** (Coolify's first-time dashboard): **only your IP**. **Remove this rule at the end of Phase 2.**
3. Note the server's **IPv4 address** in the password manager.

## Phase 2: Install Coolify
1. From PowerShell on your PC:
   ```
   ssh root@YOUR_SERVER_IP
   ```
2. On the server, update Ubuntu and switch on automatic security updates:
   ```
   apt update && apt upgrade -y && apt install -y unattended-upgrades && dpkg-reconfigure -f noninteractive unattended-upgrades
   ```
3. Then the **single-line Coolify installer**. It installs Docker and Coolify, and ends by printing `http://YOUR_SERVER_IP:8000`:
   ```
   curl -fsSL https://cdn.coollabs.io/coolify/install.sh | sudo bash
   ```
4. Open `http://YOUR_SERVER_IP:8000` **straight away**. The first visitor becomes the owner.
   - Create the admin account with a long password, then turn on **2FA** (Profile → Two-factor).
5. **Coolify's own address:**
   1. At your DNS, add an **A record** `coolify.yourdomain.com` → server IP.
   2. Coolify → **Settings → Instance's domain:** `https://coolify.yourdomain.com`.
   3. Use that address from now on.
6. **Remove the port 8000 rule** from the Hetzner firewall.

## Phase 3: Database and Redis, private, in the project canvas
In Coolify: **Projects → + Add** "dentalcrm" → environment **production**. Everything below goes into this project's canvas.

**PostgreSQL 17**
1. **+ New → Database → PostgreSQL**. Choose version **17** (image `postgres:17-alpine`). Name: `dentalcrm-db`.
2. Keep **"Make it publicly available" OFF**, so the database is reachable only from inside the server.
3. **Start** it.
4. Copy the **"Postgres URL (internal)"**: `postgres://postgres:<password>@<id>:5432/postgres`.
5. **Create the CRM's own database:** open the database → **Terminal**, then run:
   ```
   psql -U postgres -c "CREATE DATABASE dentalcrm;"
   ```
6. **Backups (extra layer):** the database's **Backups** tab → schedule daily. Optional; the CRM's own encrypted backups (Phase 6) are the main protection.

**Redis**
1. **+ New → Database → Redis**, name `dentalcrm-queue`. Keep it **not** public. **Start** it.
2. Copy the **"Redis URL (internal)"**: `redis://default:<password>@<id>:6379/0`.

The internal addresses only work inside Coolify's private Docker network. Nothing on the internet can reach them.

## Phase 4: The CRM from GitHub (Docker Compose)
1. In the same project: **+ New → Private repository (with GitHub App)**.
   1. Create the GitHub App when Coolify asks, and allow it access to **only `chromyx/dentalcrm`**.
   2. **Branch:** `main`.
   3. **Build pack:** **Docker Compose**.
   4. **Docker Compose location:** `/docker-compose.prod.yml`.
   5. Continue.
2. **The Predefined Network.** The CRM must join the network where the database and Redis live:
   - Resource → **Configuration / Advanced** → turn on **"Connect To Predefined Network"**.
   - **Why:** without it, the CRM can't find `dentalcrm-db` and the deploy fails with "could not connect to server".
3. **Environment Variables.** Coolify lists every variable from the compose file. Fill them in, and tick **"Is secret"** (or "Is literal") for every secret:

| Variable | Value | Secret? |
|---|---|---|
| `DJANGO_SECRET_KEY` | made below | ✔ |
| `DJANGO_ALLOWED_HOSTS` | `crm.yourdomain.com` | |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | `https://crm.yourdomain.com` | |
| `DJANGO_ADMIN_URL` | something hard to guess ending in `/`, e.g. `office-7f3k2/` | ✔ |
| `DATABASE_URL` | the **internal** Postgres URL from Phase 3, **with `/postgres` at the end changed to `/dentalcrm`** | ✔ |
| `REDIS_URL` | the **internal** Redis URL from Phase 3 | ✔ |
| `PRIVATE_STORAGE_BUCKET` | `ddc-private` | |
| `PRIVATE_STORAGE_ENDPOINT_URL` | R2 endpoint | |
| `PRIVATE_STORAGE_ACCESS_KEY_ID` / `PRIVATE_STORAGE_SECRET_ACCESS_KEY` | R2 keys | ✔ |
| `BACKUP_STORAGE_BUCKET` | `ddc-backups` | |
| `BACKUP_STORAGE_ENDPOINT_URL` / `BACKUP_STORAGE_REGION` | B2 endpoint and region | |
| `BACKUP_STORAGE_ACCESS_KEY_ID` / `BACKUP_STORAGE_SECRET_ACCESS_KEY` | B2 keys | ✔ |
| `BACKUP_ENCRYPTION_KEY` | made below. **Save it in the password manager first.** | ✔ |
| `SENTRY_DSN`, `META_GRAPH_VERSION` | leave empty / default | |

   **Generate the two secrets** on the server (`ssh root@YOUR_SERVER_IP`). Copy each straight into the password manager, then into Coolify.
   ```
   openssl rand -base64 48 | tr -d '\n'; echo
   ```
   That one is `DJANGO_SECRET_KEY`. Then the backup key (a valid encryption key, 44 characters ending in `=`):
   ```
   openssl rand -base64 32 | tr '+/' '-_'
   ```
4. **Deploy.** The first build takes 4–8 minutes. Coolify then:
   - builds the image
   - **runs the database migrations** and gathers the static files (automatic on every start)
   - starts the website, and waits for its health check (`/health/`) to be **healthy**
   - starts the **worker** (nightly backups, the weekly restore test, preventiv expiry, Meta and Google sync)

## Phase 5: Domain and HTTPS
1. At your DNS, add an **A record** `crm.yourdomain.com` → server IP.
   - **If the DNS is at Cloudflare:** set it to **"DNS only" (grey cloud)**, so Let's Encrypt can issue the certificate.
2. Coolify → the CRM resource → service **web** → **Domains:** `https://crm.yourdomain.com:8000`.
   - The `:8000` tells Coolify which **container port** to send traffic to. Visitors still use normal HTTPS on port 443.
   - The **worker** gets **no** domain.
3. **Save → Redeploy.** Coolify's proxy requests the **Let's Encrypt** certificate by itself and renews it automatically.
4. Open `https://crm.yourdomain.com`. You should see the login page with the DREAM band.

## Phase 6: First login, checks, backups
**The container terminal:** Coolify → the CRM resource → **Terminal** → choose the **web** container. Everything below is typed there.

1. **Migrations.** They already ran at start. To run them by hand:
   ```
   python manage.py migrate
   ```
2. **The administrator login.** Use your own username and a long passphrase, and store it in the password manager.
   ```
   DJANGO_ADMIN_USERNAME=clinic DJANGO_ADMIN_PASSWORD='a long passphrase you choose' python manage.py ensure_admin
   ```
   Then type `history -c`, so the password isn't kept in the terminal history.
3. **Changing that password later:**
   ```
   python manage.py changepassword clinic
   ```
4. **Checks before real patients (all must pass):**
   1. Log in → **Settings**:
      - clinic details
      - **logo** (`docs/brand/logo-wide.png`)
      - **app icon** (`docs/brand/logo-stacked.png`)
      - exchange rate
      - price list
   2. **Settings → System check:** everything **OK**.
   3. **A test preventiv** for a test person: PDF preview, Save and mark as sent, open the PDF on your phone, share it to yourself on WhatsApp.
   4. **A profile photo** from your phone camera. It must appear in Cloudflare → `ddc-private`.
   5. **Backups:** Settings → Backups → **Back up now**, then **Test a restore now**. Both must say **OK**, and B2 must show the backup in `ddc-backups`. Or in the terminal:
      ```
      python manage.py backup_now
      ```
      ```
      python manage.py test_restore
      ```
   6. **Log out**, open `https://crm.yourdomain.com/settings/`, and check that it asks for the login.
   7. **Archive** the test person and the test preventiv.
   8. **Install on your phone:** Chrome ⋮ → Add to Home screen, or Safari Share → Add to Home Screen.
   9. **Uptime alert:** add `https://crm.yourdomain.com/health/` in UptimeRobot (free).
5. **Your data from this PC:** the leads imported from Meta come in again by themselves (Phase 7). Anything typed by hand on this PC can be moved over with the backup and restore steps in [BACKUPS.md](BACKUPS.md). Claude does this with you.

## Phase 7: Meta and Google Calendar on the live address
1. **Meta:**
   - live Settings → **Meta** → paste the same key from your password manager → **Check and connect** → **Sync now**.
   - Leads from the last 14 days arrive.
2. **Google Calendar:**
   1. In Google Cloud → Credentials → your OAuth client → **add the redirect URI** `https://crm.yourdomain.com/settings/google/callback/`.
   2. Live Settings → **Google Calendar** → paste the Client ID and secret → **Connect with Google**.
3. **Turn the CRM on this PC off** afterwards (`docker compose down`), so Meta leads aren't imported in two places.

---

## Backups on this setup
| Layer | What | When | Where |
|---|---|---|---|
| **1. The CRM's own backups (main)** | Full database dump + every new photo/document once, **encrypted with your key**, checked straight away | Nightly 02:30; monthly on the 1st | Backblaze B2 (another company) |
| **2. Weekly restore test** | The newest backup really restored into a throw-away database, every table and file compared | Sundays 04:30 | Same server; deleted afterwards |
| **3. Hetzner server backups** | A copy of the whole server | Daily, 7 kept | Hetzner |
| *(optional)* Coolify database backups | An extra database dump | Your choice | Can point to B2 too; **not** encrypted with your key |

**If the whole server is lost:**
1. Buy a new server: repeat Phases 1–5, or restore the Hetzner server backup.
2. Restore the newest backup folder from B2. The steps are in [BACKUPS.md](BACKUPS.md).

## Updates to the CRM
- **How an update goes live:** Claude works on `develop`, runs the tests, and merges into `main`.
  - In Coolify, turn on **Auto Deploy** (Webhooks) so every push to `main` deploys by itself, or press **Redeploy**.
  - Database changes run on start.
- **If an update misbehaves:** Coolify → the resource → **Deployments** → redeploy the previous one.

## Your jobs as the server owner (a few minutes a month)
- **Ubuntu:** security updates install by themselves. Reboot from the Hetzner console when asked (rarely).
- **Coolify:** update from its dashboard when it offers, after reading the release note.
- **Each month:**
  - glance at Settings → Backups (all green) and at UptimeRobot
  - look at the server's disk and memory in Coolify (**Servers → dentalcrm**)
- **In the password manager:**
  - the SSH key passphrase
  - the Hetzner and Coolify logins
  - the CRM admin password
  - **the backup key**

## Being a good admin and a good developer
**Security habits:**
- **Logins:**
  - SSH **only with your key**: no passwords. In `/etc/ssh/sshd_config` set `PasswordAuthentication no`, then `systemctl restart ssh`.
  - **2FA** on Hetzner, Coolify, GitHub, Cloudflare, Backblaze, Meta and Google.
- **The firewall:** keep it as in Phase 1. Open only 22 (your IP), 80 and 443. If your home IP changes, update the SSH rule in the Hetzner console.
- **The CRM's own logins:** one account per person (**Settings → Users**), never shared. Switch people off when they leave.
- **Secrets:** the password manager only, never chat, email or git. If one may have leaked, generate a new one and change it in Coolify.

**Every week (5 minutes):**
- Settings → Backups: last backup and Sunday's restore test **OK**.
- Coolify → the CRM → **Logs**: no repeating red errors.
- Hetzner graphs: CPU, memory and disk well below the limit (disk under 70%).

**Every month:**
- Update Coolify when it offers, after reading its release note.
- Reboot the server from the Hetzner console if Ubuntu asks (a minute of downtime: do it in the evening).
- Test a real restore once a quarter with Claude, following [BACKUPS.md](BACKUPS.md), so you know it works when you need it.

**How changes reach the clinic:**
1. Claude works on `develop` and runs all tests (the whole-flow test included).
2. Only then into `main`, and Coolify deploys.
3. If anything looks wrong: Coolify → **Deployments** → redeploy the previous one, then tell Claude.
4. Never edit code or the database directly on the server. Everything goes through git, so every change is recorded and can be undone.

**When something breaks:**
- **CRM unreachable:**
  1. Is the server up (Hetzner console)?
  2. Coolify → is the resource **healthy**?
  3. Logs.
  4. Redeploy.
- **Meta or Google stopped:** the CRM shows it on Today. Reconnect in Settings.
- **The server is lost:** Phases 1–5 on a new server, then restore from B2 ([BACKUPS.md](BACKUPS.md)).

**Other clinics:** see [NEW_CLINIC.md](NEW_CLINIC.md) (one copy per clinic).

## Recommendations
- **One server per clinic.** If the CRM is installed for another clinic, give it its own server and its own Coolify project. Their data never touch.
- **Sentry (free, EU region):** worth switching on after launch. You hear about errors before the clinic does.
- **HSTS preload:** decide after a few weeks live; it's hard to undo.
