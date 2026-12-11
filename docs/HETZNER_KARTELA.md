# Hetzner and the server for Kartela: what to do and what to change (2026-12-11)

The plan is in [`PLAN_KARTELA.md`](PLAN_KARTELA.md). The original setup (server, Coolify, backups) is in [`DEPLOY.md`](DEPLOY.md).

**Today:** one Hetzner server (CPX22, Nuremberg) with Coolify, the program, PostgreSQL and Redis. Files are on
Cloudflare R2 and backups on Backblaze B2. DREAM runs on it at `dentalcrm.2.28.204.105.sslip.io`.

**Rule:** the server grows **when measurements say so** (step KT9 adds them), not before. Hosting stays a small part
of the income: about 5–8% of the income in every scenario of the 2026-12-11 analysis.

---

## 1. Now (this week): 30 minutes

1. **Check what you really pay.**
   - Hetzner Console → your project → the server: note its **type** (CPX22?).
   - Then **Billing → Invoices**: note the **monthly price**.
   - Hetzner raised cloud prices on **1 April 2026** (all servers, old ones too: CPX22 went from €5.99 to €7.99) and again on **15 June 2026** (only **new orders and rescales**: CPX22 now **€19.49** in Germany).
   - If you pay about €8 + IPv4 + backups, you are on the **old price**. Keep it.
   - **Write the type and price at the end of this file** (section 6).
2. **Do not resize ("Rescale") the server for now.** These move an old server to **today's price list**, which is about 2.4× higher for a CPX22:
   - a rescale, up **or down**;
   - moving it to a project with another currency;
   - restoring a deleted server.

   A rebuild does not. Resize only when step KT9's measurements show the need.
3. **Two-step login on Hetzner:** Console → your account (top right) → Security → **Two-factor authentication**. Do the same on Coolify, Cloudflare, Backblaze and GitHub if anything is still missing (DEPLOY.md, "Security habits").
4. **Hetzner backups stay on:** Server → Backups (7 daily copies, +20% of the server price). They are already on since 2026-11-20; just check.
5. **Firewall:** Firewalls → `dentalcrm-web`.
   - **80 and 443:** open to everyone.
   - **22 (SSH):** if your home or office internet has a **fixed IP**, allow 22 **only from that IP**. If not, leave it: only SSH keys can log in.
   - **No other port open.**
6. **Rename the project** (optional, no effect on the server): Console → project "Dream Dental" → Settings → name "Kartela".
7. **Billing details:** once you have your NIPT (PLAN_KARTELA, "What the owner does"), put that name, address and tax number on the Hetzner account (Account → Billing details), so the invoices are a cost of the business.

## 2. The domain (when you buy kartela.al): 30 minutes + DNS wait

1. Buy **`kartela.al`** at an Albanian registrar (and `kartela.com` if it is free). **Only after** the trademark search (PLAN_KARTELA checklist).
2. Make a free **Cloudflare** account (you already have one for R2) → **Add a site** `kartela.al` → Cloudflare gives two **name servers** → enter them at the registrar.
   - **Why Cloudflare:** each clinic gets its own address (`emri.kartela.al`). One "wildcard" certificate covers them all, and that needs a DNS provider with an API, which Cloudflare has.
3. In Cloudflare **DNS**, add three records, all **DNS only** (grey cloud):
   - `A  kartela.al  → 2.28.204.105`
   - `A  *.kartela.al  → 2.28.204.105` (every clinic)
   - `A  coolify.kartela.al  → 2.28.204.105` (Coolify's own address)
4. **Do not change Coolify yet.** At step KT4/KT11, Claude writes the exact Coolify steps:
   - the wildcard certificate (Coolify's proxy with a Cloudflare API token);
   - the `*.kartela.al` domain on the web service;
   - the new variables (`KARTELA_BASE_DOMAIN` and others);
   - the old sslip address forwarding to `dream.kartela.al`;
   - the new Google/Meta return addresses.

## 3. Before step KT4 (the big change): 10 minutes

1. **Snapshot:** Server → **Snapshots** → **Take snapshot** "before-kartela".
   - It is a copy you can return to in minutes, separate from the daily backups.
   - It costs a little per GB a month: **delete it** 2–4 weeks after KT11 has gone well.
2. In the program: **Settings → Backups → Back up now**, then **Test a restore now**. Both must be green.

## 4. When the first outside clinic signs (step KT9/KT11): about 1 hour, Claude writes the steps

**A second server for the database only**, so the program and the database no longer share one machine:

1. Console → **Networks** → Create network `kartela-private` (private addresses, free). Attach the current server.
2. Console → **Add server**:
   - Nuremberg, Ubuntu 24.04;
   - shared vCPU, 4 GB+ RAM. Type chosen from section 5:
     - **CX33 (€8.49)** if Hetzner lets you order CX again (today "currently unavailable");
     - otherwise **CPX22 (€19.49)**;
     - or **CPX22 in Helsinki (€16.49)**, also in the EU, a little farther from Albania.
   - backups **on**;
   - attached to `kartela-private`;
   - **no public port** except SSH;
   - name `kartela-db`.
3. Firewall `kartela-db`: SSH only (22). PostgreSQL is reachable **only** over the private network.
4. Claude then moves PostgreSQL there with a short planned stop, and turns on the **continuous WAL copy to B2** (restore to any minute).
5. New B2 bucket `kartela-wal` with **its own key** (Backblaze → Buckets → Create; Application Keys → a key for that bucket only).
6. **Sentry** (free plan): a project "kartela". The key goes into the Coolify variable `SENTRY_DSN`.

## 5. How the server grows (decided by measurements, not by the number of clinics)

**Measured by KT9:**
- the slowest 5% of page loads (p95);
- CPU and memory of web, worker and database;
- PDFs per hour (a preventiv PDF takes ~2 s of CPU today);
- database and file growth per clinic.

| When the measurements show… | Change at Hetzner |
|---|---|
| First outside clinic | Database on its own server, private network, WAL to B2 (section 4) |
| p95 > 0.5 s at the busiest hour, or CPU > 60% for hours | Larger program server, or a **second program server + Load Balancer** (LB11) |
| Background jobs slow the pages (PDFs, backups, Meta) | Worker on its own small server |
| Database CPU > 50% at peak or memory full | Database server with **dedicated vCPU** (CCX line) and a **standby copy** on a second server |
| ~100+ clinics | Compare with **dedicated servers** (Hetzner Robot): more power per euro. Ask Hetzner for a quote |

**Example budget at today's list prices** (Germany, excl. VAT, servers + 20% backups + IPv4). The types are examples, to be replaced by the KT9 measurements:

| Clinics | Example setup | Hosting / month | Income / month (≈ €60 a clinic) |
|---|---|---|---|
| 10 | Today's CPX22 (old price ≈ €8) + database CPX22 (€19.49) + backups | ≈ €35–40 | ≈ €600 |
| 25 | Program CPX32 (€35.49) + database CPX32 (€35.49) + backups | ≈ €90 | ≈ €1,500 |
| 50 | 2 × CPX32 program + LB11 (€7.49) + database CCX23 (€85.99) + standby CCX13 (€42.99) + backups | ≈ €240 | ≈ €3,000 |
| 100 | 2 × CPX42 program (€69.49 each) + LB + worker CPX32 + database on 2 × dedicated AX42 (€99 each, €49 setup) | ≈ €430 | ≈ €6,000 |
| 250 | 3 × CPX42 + LB + worker + database on 2 × AX102 (from €259, €129 setup) | ≈ €900 | ≈ €15,000 |

**Storage** comes on top: at about 12 GB of photos per clinic a year (DREAM's figure), 250 clinics add about 3 TB a year, or roughly €60 a month on R2 + B2 after the first year, growing each year.

Files (photos, X-rays) stay on **Cloudflare R2**: about $0.015 per GB a month, no download fees. Backups stay on
**Backblaze B2**: about $6–7 per TB a month. Neither needs Hetzner.

### Hetzner prices today (checked 2026-12-11 on hetzner.com, € a month excl. VAT)

| Type | Germany | Helsinki | Note |
|---|---|---|---|
| CX23 / CX33 / CX43 / CX53 | 5.49 / 8.49 / 15.99 / 29.49 | same | Shown "currently unavailable" to order |
| CPX22 / CPX32 / CPX42 | 19.49 / 35.49 / 69.49 | 16.49 / 29.99 / 58.99 | Helsinki 15% cheaper since 10 Nov 2026 |
| CCX13 / CCX23 (dedicated vCPU) | 42.99 / 85.99 | 36.49 / 72.99 | For the database later |

**Extras:**
- **IPv4:** €0.50 a month (IPv6 free).
- **Backups:** +20% of the server price.
- **Snapshots:** €0.0143 per GB a month.
- **Volumes:** €0.0572 per GB a month.
- **Load Balancer LB11:** €7.49.
- **Networks and firewalls:** included.
- **Object Storage:** €6.49 a month base, 1 TB included. Not needed: R2 and B2 keep files and backups at two other companies.
- **Dedicated servers:** AX42 €99 a month + €49 setup; AX102 from €259 + €129 setup.

**Sources:**
- <https://www.hetzner.com/cloud/regular-performance>
- <https://www.hetzner.com/pressroom/statement-price-adjustment/>
- <https://www.hetzner.com/pressroom/standardization-and-price-adjustment-of-our-server-products/>
- <https://www.hetzner.com/pressroom/price-reduction-cloud-servers-in-helsinki-now-15-percent-cheaper/>
- <https://docs.hetzner.com/cloud/billing/faq/>
- <https://www.hetzner.com/dedicated-rootserver/matrix-ax/>


## 6. Write here what you found (step 1)

| Date | Server type | Monthly price on the invoice | Backups on? | Notes |
|---|---|---|---|---|
| | | | | |
