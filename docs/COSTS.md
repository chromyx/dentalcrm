# What the app costs to run (Hetzner + Coolify, decided 2026-10-25)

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
| Hetzner server, 4 GB RAM / 40 GB disk (e.g. CX22) | ≈ €4–5 | Holds the CRM, database, Redis and Coolify. The disk only needs the database and the programs: ~10 GB used. |
| Hetzner public IPv4 address | ≈ €0.50–0.60 | |
| Hetzner server backups (+20%) | ≈ €1 | A copy of the whole server, 7 days |
| Cloudflare R2, private files | **€0** while under 10 GB, then ≈ €0.015 per GB (28 GB ≈ €0.30) | No download fees |
| Backblaze B2, backups | €0 under 10 GB, then ≈ $6–7 per TB | See the recommendation below |
| Domain | €0 if you own it (a subdomain), else €10–15 / year | |
| Uptime alerts (UptimeRobot) and error alerts (Sentry), free plans | €0 | |
| **Total** | **≈ €6–8 / month** | Render would have been ≈ €57 |

A larger 8 GB server (e.g. CX32) adds ≈ €3–4 a month. It's only needed if the CRM feels slow; resizing is two clicks.

## ⚠️ Recommendation: make photo backups incremental (step A10b)
Today's backup copies **all** photos every night and keeps 30 daily plus 12 monthly copies.
- **Small now:** about 160 GB of backup storage after a year at 20 patients/month, roughly €1/month.
- **At 50 patients/month:** about **1 TB after the first year and about 2 TB after the second**, roughly €6–13/month. Every night the server would also have to encrypt and upload everything, for longer and longer.

**Better:**
- **The database:** dumped nightly as now (small).
- **Each photo:** encrypted and stored **once**, when it's new. Nothing is ever re-uploaded.

Backups then stay about the size of the photo collection itself (≈ 30 GB after a year at the high end), which costs cents a month, and the nightly run stays a few minutes. This fits well before the first photos arrive (step B4), so it's in the plan as **A10b**.

## Cheaper still? Not recommended
- **Photos on the server disk instead of R2:** saves nothing (R2 is free at this size), but puts photos and database on one machine and fills the disk.
- **No B2 (backups only at Hetzner):** saves under €1, but one company's failure or one locked account could take everything. Medical records need the second, independent copy.
- **A 2 GB server:** too tight for Coolify, PostgreSQL, the PDF engine and the worker together.

## Not needed
App Store or Play Store accounts (the CRM installs from the browser), SMS services, paid PDF services, CRM licences, separate SSL certificates (free and automatic through Coolify).
