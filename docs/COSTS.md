# What the app costs to run (Hetzner + Coolify)

These are estimates from October 2026, before tax. Check the prices when you sign up.

## Your numbers
- **20–30 new patients a month, at most 50.**
- **6–10 photos per patient,** plus about one X-ray or scan, the preventiv PDFs and a few documents.
- **Leads:** assumed 5× the patients (100–250 a month). Leads are only text, so they barely count.

## How much space that takes
**Per patient:**
| Item | Low | High |
|---|---|---|
| Photos: 6–10, kept **original** as the spec requires (iPhone HEIC ≈ 2–2.5 MB; JPEG ≈ 3–5 MB) | 15 MB | 40 MB |
| X-ray or scan | 2 MB | 3 MB |
| Preventiv PDFs (≈ 70 KB each, with versions) | 0.2 MB | 0.5 MB |
| Consent forms and other documents | 1 MB | 2 MB |
| Small preview images for fast browsing (step B4) | 1 MB | 1.5 MB |
| **Files per patient** | **≈ 19 MB** | **≈ 47 MB** |
| Database (text: patient, notes, contacts, preventiv lines, history) | 0.1 MB | 0.3 MB |

**Over time:**
| | 20 patients/month, low | 30/month, typical | 50/month, high |
|---|---|---|---|
| Files per month | 0.4 GB | 1 GB | 2.4 GB |
| **Files after 1 year** | **4.6 GB** | **12 GB** | **28 GB** |
| Files after 3 years | 14 GB | 36 GB | 85 GB |
| Database after 1 year, including leads and history | < 0.2 GB | ≈ 0.3 GB | < 0.5 GB |

**Conclusions:**
- **Text costs nothing.** Even after years the database stays well under 1 GB.
- **Only photos matter,** and they live on Cloudflare R2, not on the server.

## Monthly cost
| Item | Year 1 | Notes |
|---|---|---|
| Hetzner server **CPX22** (2 AMD vCPU / 4 GB / 80 GB), Nuremberg — what runs today | **€19.49** (cap; €0.0312/h) | Holds Coolify, DREAM (web, worker, PostgreSQL, Redis), the operator panel and the website. 12 GB of 75 GB disk used: photos are on R2 |
| Public IPv4 address | €0.50 | |
| Hetzner server backups (+20% of the server) | €3.90 | A copy of the whole server, 7 days |
| Cloudflare R2, private files | **€0** while under 10 GB, then ≈ €0.015 per GB (28 GB ≈ €0.30) | No download fees |
| Backblaze B2, backups | €0 under 10 GB, then ≈ $6–7 per TB | Incremental since A10b: about the size of the photo collection |
| Domain | €0 if you own it (a subdomain), else €10–15 / year | |
| Uptime alerts (UptimeRobot), error alerts (Sentry), HTTPS (Let's Encrypt) | €0 | |
| **Total today** | **≈ €24 / month** (Hetzner's real bill; R2/B2 still €0) | Render would have been ≈ $61 |

**Correction 2026-12-17 (from the owner's Hetzner usage page):** this table used to say €6–9 because the plan was a
CX22 (€4–5); the server actually bought is a **CPX22**, which Hetzner prices at €19.99 incl. IPv4 in Nuremberg. The
photos do not change the Hetzner bill: it is per hour, the same with or without files. The October invoice (€5.09)
was low only because the server ran a few days that month.

**Cheaper and bigger:** the **CX33** (4 vCPU / 8 GB / 80 GB) is €8.99 incl. IPv4 + €1.80 backups ≈ **€10.80 / month**:
half the price and twice the memory. A rescale from CPX22 to CX33 keeps the disk (80 GB → 80 GB), needs the server off
for a few minutes (do it at night) and is done in Hetzner → the server → Rescale. Hetzner showed CX types as "currently
unavailable" on 2026-12-17: try again if the button is grey.
DREAM pays today's Nuremberg price (the bill's €0.0312/h = the current list), not an older cheaper one. **Helsinki**
is cheaper for CPX: CPX22 €16.49 + €0.50 IPv4, CPX32 (8 GB, 160 GB) €29.99 (create page, 2026-12-17). DREAM stays in
Nuremberg: moving it means a new IP, which breaks the sslip address printed on receipts' QR codes. A new server
(kartela-1) can go to Helsinki. Prices from hetzner.com, 2026-12-17, excl. VAT.

**Memory measured 2026-12-17** (`docker stats`): one clinic copy ≈ **1 GB** (web 390 MB + worker 460 MB + PostgreSQL
120 MB + Redis 10 MB); Coolify ≈ 0.6 GB; operator panel ≈ 0.25 GB. The 4 GB server has ≈ 1.4 GB free: room for one
more small clinic at most.

## Cost per clinic
| Where the clinic runs | Server | Per clinic / month |
|---|---|---|
| Shared **CX33** (8 GB), ~6 clinics | €10.80 | **≈ €1.80** |
| Shared **CX43** (16 GB), ~13 clinics | €16.49 + €3.30 backups ≈ €19.80 | **≈ €1.50** |
| Own **CX23** (4 GB) | €5.99 + €1.20 backups | **≈ €7.20** |
| Photos and backups (R2 + B2) | free up to 10 GB each for the whole account, then ≈ €0.015/GB (R2), ≈ $0.006/GB (B2) | **cents** (a 5 GB clinic ≈ €0.10) |

Plus once a year the domain. Gmail for e-mail is free; WhatsApp sending is off. At €39 a month, a shared clinic
costs about €2 of it.

## Backups stay small (step A10b, done)
- **The database** is dumped in full every night. It's small.
- **Each photo** is encrypted and stored **once**, when it's new, and never re-uploaded.

Backups stay about the size of the photo collection itself (≈ 30 GB after a year at the high end), which costs cents a month. Copying everything every night would have reached about 1 TB in a year at 50 patients a month.

## Not recommended
- **Photos on the server disk instead of R2:** saves nothing (R2 is free at this size), but puts photos and database on one machine and fills the disk.
- **No B2 (only Hetzner's server backups):** one company's failure or one locked account could take everything. Medical records need the second, independent copy.

## Not needed
App Store or Play Store accounts (the CRM installs from the browser), SMS services, paid PDF services, CRM licences, separate SSL certificates (free and automatic through Coolify and Let's Encrypt).
