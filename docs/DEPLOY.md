# Going live: Railway Hobby, step by step

**Decision:** Railway Hobby ($5/month plan). Render (~$61/month) and the self-hosted Hetzner + Coolify server are no longer used.

**Who does what:**
- **You:** create the accounts, pay, and type the secrets into the dashboards. Secrets never go into chat or email.
- **Claude:** prepares and checks everything else, and guides you screen by screen.

**Rule (spec §26):** enter real patients only after step 9 passes.

## What you will have
One Railway **project** with four services, connected by Railway's private network:

| Service | What it does | Public? |
|---|---|---|
| **web** | The CRM website (this repository, `railway/web.toml`) | Yes, at `https://crm.yourdomain.com` |
| **worker** | Background jobs: reminders, preventiv expiry, nightly backups, weekly restore tests (`railway/worker.toml`) | No |
| **Postgres** | PostgreSQL **17**, holds all text and data (no photos) | No |
| **Redis** | The job queue between web and worker | No |

Outside Railway:
- **Cloudflare R2** (EU): photos, X-rays, PDFs.
- **Backblaze B2** (EU Central): the encrypted backups, at a **different company**.

**Costs:** see [COSTS.md](COSTS.md). In short:
- **Railway:** the $5 plan includes $5 of usage. Four services that are always on use a little more, so expect **≈ $8–12 a month** in total.
- **R2 and B2:** about €0 for the first year.

**Storage limit (5 GB on Hobby):** only the database uses Railway storage. After a year it is well under 0.5 GB, because photos are on R2.

## 0. Before you start
- **GitHub:** the repository `chromyx/dentalcrm` is **private**. Railway deploys from **`main`**.
- **Password manager:** have one ready (Bitwarden / 1Password).
- **Railway account:** sign up with GitHub at railway.com, choose **Hobby**, and turn on **2-factor authentication** (Account → Security).

## 1. Private file storage: Cloudflare R2
1. Cloudflare → **R2** → **Create bucket** `ddc-private`, location **EU jurisdiction**, public access **off**.
2. **Manage API tokens → Create token:**
   - permission: **Object Read & Write**
   - scope: **only `ddc-private`**
3. Into your password manager:
   - Access Key ID
   - Secret Access Key
   - the S3 endpoint `https://<account-id>.eu.r2.cloudflarestorage.com`

## 2. Backup storage: Backblaze B2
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

## 3. The Railway project, database and Redis
1. Railway → **New Project → Empty project**. Rename it `dentalcrm`.
2. **Region:** for every service below, open **Settings → Deploy → Region** and choose **EU West (Amsterdam)**. Patient data then stays in the EU.

**PostgreSQL 17:**
1. In the project: **+ Create → Database → PostgreSQL**. Rename the service to **`Postgres`**; the variables below use that exact name.
2. **Check the version before anything else:** Postgres → **Settings → Source → image**. It must end in **`:17`**, e.g. `ghcr.io/railwayapp-templates/postgres-ssl:17`.
   - If it shows another number, change it to `:17` and redeploy, **while the database is still empty**.
   - The CRM's backup tools are version 17.
3. **Don't** add a public TCP proxy. Postgres → **Settings → Networking** must show only the **private** address `postgres.railway.internal`.

**Redis:**
1. **+ Create → Database → Redis**. Rename the service to **`Redis`**.
2. Again **no public proxy**. It is reached only at `redis.railway.internal`.

**The private network:** every Railway project has its own private network, and it is **already switched on**. Services reach each other at `<name>.railway.internal`. Nothing outside the project can reach the database or Redis, because they have no public address.

## 4. The CRM: web and worker
**The web service:**
1. **+ Create → GitHub Repo** → allow Railway's GitHub app access to **only `chromyx/dentalcrm`** → pick it. Rename the service to **`web`**.
2. **Settings:**
   - **Source → Branch:** `main`
   - **Config-as-code → Railway Config File:** `/railway/web.toml`. This sets the start command, the migrations before each deploy, and the health check.
   - **Region:** EU West

**The worker service:**
1. **+ Create → GitHub Repo** → `chromyx/dentalcrm` again. Rename it **`worker`**.
2. **Settings:**
   - **Branch:** `main`
   - **Railway Config File:** `/railway/worker.toml`
   - **Region:** EU West
   - **Replicas: 1.** Never more: the scheduler for nightly jobs must run only once.
3. **Networking:** no domain. The worker is not public.

Don't press Deploy yet. Do step 5 first.

## 5. Variables (and hiding secrets)
Both **web** and **worker** need the same variables. Put them in one place:

1. Project → **Settings → Shared Variables** (environment `production`). Add each row below.
2. **Hide every secret:** after adding it, open its **⋮** menu → **Seal**. A sealed value can be used by the app but never shown again in the dashboard, logs or exports. Your password manager stays the only place to read it.
3. Then, on **web** and on **worker**, open **Variables → Shared Variable**, and add them all to the service.

| Variable | Value | Seal? |
|---|---|---|
| `DJANGO_SETTINGS_MODULE` | `config.settings.prod` | |
| `DJANGO_SECRET_KEY` | a long random string (made as shown below) | ✔ |
| `DJANGO_ALLOWED_HOSTS` | `crm.yourdomain.com` | |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | `https://crm.yourdomain.com` | |
| `DJANGO_ADMIN_URL` | something hard to guess ending in `/`, e.g. `office-7f3k2/` | ✔ |
| `DATABASE_URL` | `${{Postgres.DATABASE_URL}}`: typed exactly like this; Railway fills in the **private** address | |
| `REDIS_URL` | `${{Redis.REDIS_URL}}`: typed exactly like this | |
| `TIME_ZONE` | `Europe/Tirane` | |
| `PRIVATE_STORAGE_BUCKET` | `ddc-private` | |
| `PRIVATE_STORAGE_ENDPOINT_URL` | from step 1 | |
| `PRIVATE_STORAGE_ACCESS_KEY_ID` | from step 1 | ✔ |
| `PRIVATE_STORAGE_SECRET_ACCESS_KEY` | from step 1 | ✔ |
| `BACKUP_STORAGE_BUCKET` | `ddc-backups` | |
| `BACKUP_STORAGE_ENDPOINT_URL` / `BACKUP_STORAGE_REGION` | from step 2 | |
| `BACKUP_STORAGE_ACCESS_KEY_ID` | from step 2 | ✔ |
| `BACKUP_STORAGE_SECRET_ACCESS_KEY` | from step 2 | ✔ |
| `BACKUP_ENCRYPTION_KEY` | a **new** backup key (below). **Store it in your password manager first.** | ✔ |
| `SENTRY_DSN` | leave out for now | |

`DATABASE_URL` and `REDIS_URL` are **references**: they point at the other services' private addresses and contain their passwords. Railway keeps them hidden and updates them by itself.

**Make the secret key and the backup key on your PC** (with Docker running):
```
docker compose exec web python -c "import secrets; print(secrets.token_urlsafe(50))"
```
```
docker compose exec web python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```
Copy each result straight into the password manager, then into Railway.

## 6. Deploy and the domain with HTTPS
1. Press **Deploy** (or **Apply changes**) on **web** and **worker**. The first build takes 3–6 minutes. Railway then:
   - builds the image from the `Dockerfile`
   - runs the **database migrations** (`preDeployCommand`)
   - starts the website, and waits until `/health/` answers
   - starts the worker
2. **Custom domain:** web → **Settings → Networking → Custom Domain** → `crm.yourdomain.com`, port **8000**. Railway shows a **CNAME** record (and sometimes a **TXT** record to prove the domain is yours).
3. At your domain registrar or DNS provider, add exactly those records.
   - **If the domain's DNS is on Cloudflare:** set the CNAME to **"DNS only" (grey cloud)**, at least until Railway shows the domain as verified.
4. Within minutes Railway shows ✔ and issues the **HTTPS certificate automatically** (Let's Encrypt), renewed by itself. Railway's proxy handles HTTPS. The CRM already trusts it and redirects any `http://` visit to `https://`.
5. Open `https://crm.yourdomain.com`. You should see the login page.

**Don't** add a "Railway-provided domain" (`…up.railway.app`) for the web service. If one exists, remove it, so the CRM has only your own address.

## 7. Commands on the server (Railway CLI)
Some steps need a command run inside the live CRM. Install the **Railway CLI** on your PC once. In PowerShell:
```
npm install -g @railway/cli
```
(If `npm` is missing, install Node.js LTS from nodejs.org first.)

Then, in the project folder:
```
railway login
```
```
railway link
```
`railway link`: choose the `dentalcrm` project, environment `production`.

**Open a shell inside the live web service:**
```
railway ssh --service web
```
Everything below is typed inside that shell. Type `exit` to leave.

**Migrations:** these run by themselves on every deploy. To run them by hand:
```
python manage.py migrate
```

## 8. The administrator login
Inside `railway ssh --service web`, run this with your own username and a long password:
```
DJANGO_ADMIN_USERNAME=clinic DJANGO_ADMIN_PASSWORD='a long passphrase you choose' python manage.py ensure_admin
```
Store the password in your password manager. Then run `history -c` and `exit`, so the password isn't left in the shell history.

## 9. Check before real patients (all must pass)
1. Log in, then **Settings**: clinic details, logo, PDF colours, exchange rate, price list.
2. **Settings → System check:** everything **OK**.
3. **Test preventiv** for a test person: preview it, mark it as sent, open it on your phone, and **Share** it to yourself on WhatsApp.
4. **Profile photo** from your phone camera. Then check in Cloudflare that it appeared in `ddc-private`.
5. **Backup and restore check.** Either in **Settings → Backups** (press **Back up now**, then **Test a restore now**), or inside `railway ssh --service web`:
   ```
   python manage.py backup_now
   ```
   ```
   python manage.py test_restore
   ```
   Both must say **OK**, and Backblaze must show the backup in `ddc-backups`.
   - **The restore test** creates a throw-away database `dentalcrm_restore_test` on the same Postgres, fills it from the backup, compares every table and file, and deletes it. Railway's `postgres` user is allowed to do this; nothing needs setting.
6. **Log out**, open `https://crm.yourdomain.com/settings/`, and check that it asks for the login.
7. **Archive** the test person and the test preventiv.
8. **Install on your phone** (Chrome ⋮ → Add to Home screen / Safari Share → Add to Home Screen).
9. **Free uptime alert:** add `https://crm.yourdomain.com/health/` in UptimeRobot.
10. **Spending alert:** Railway → **Workspace → Usage → Usage limits**. Set a **custom email alert at $10**, and a **hard limit of $25**.
    - **Hard limit:** above it, Railway stops the services. That's a safety net against a runaway bill, not a target.

## Backups on Railway
| Layer | What | When | Where |
|---|---|---|---|
| **1. The CRM's own backups (main)** | Full database dump plus every new photo/document (each stored once), **encrypted with your key**, checked straight away | Every night 02:30; monthly on the 1st | Backblaze B2 (another company) |
| **2. Weekly restore test** | The newest backup really restored into a throw-away database, and every table and file compared | Sundays 04:30 | On Railway's Postgres; deleted afterwards |
| *(optional)* Railway volume backups | Postgres → **Backups** tab → schedule daily | Your choice | Railway; **not** encrypted with your key, and uses storage |

**If Railway is lost or the database is damaged:**
1. Create a new Railway project, following steps 3–6. Any other host with Docker works too.
2. Restore the newest backup folder from B2 with `restore_backup --folder …`. Add `--into-private-storage` only if R2 was also lost. The steps are in [BACKUPS.md](BACKUPS.md).
3. Check, then point the domain at the new service.

## Updates to the CRM
- **How an update goes live:** Claude works on `develop` and merges into `main` when a step is finished and tested. **Every push to `main` deploys by itself**: Railway builds, runs the migrations, and switches over only when the health check passes.
- **If an update misbehaves:** web (and worker) → **Deployments** → the previous one → **⋮ → Rollback**.
- **Logs:** each service → **Logs** (kept 7 days on Hobby).

## Your jobs as the owner (a few minutes a month)
- **Each month:** glance at **Settings → Backups** in the CRM (all green), the **Railway usage** page, and check that the UptimeRobot alerts work.
- **Keep in your password manager:** the Railway login (with 2FA), the CRM admin password, and **the backup key**.
- There is no server to update: Railway maintains the machines.

## Later decisions
- **HSTS preload:** decide after a few weeks live; it's hard to undo.
- **Error alerts (Sentry):** free plan, EU region. Patient data is stripped before sending.
