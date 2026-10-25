# What the app costs to run (Railway Hobby)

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
- **Only photos matter,** and they live on Cloudflare R2, not on Railway.

## Monthly cost
| Item | Year 1 | Notes |
|---|---|---|
| Railway Hobby plan | $5, **including $5 of usage** | |
| Railway usage above the $5 | ≈ $3–7 | Four services always on: web (2 workers), worker (1 process), PostgreSQL, Redis. Together ≈ 0.6–0.9 GB memory and very little CPU. Railway bills memory ≈ $10 per GB per month, CPU ≈ $20 per vCPU per month, storage ≈ $0.15 per GB per month. Check the Usage page after the first week. |
| Railway storage (database volume) | cents | < 0.5 GB after a year; the Hobby limit is 5 GB |
| Cloudflare R2, private files | **€0** while under 10 GB, then ≈ €0.015 per GB (28 GB ≈ €0.30) | No download fees |
| Backblaze B2, backups | €0 under 10 GB, then ≈ $6–7 per TB | Incremental since A10b: about the size of the photo collection |
| Domain | €0 if you own it (a subdomain), else €10–15 / year | |
| Uptime alerts (UptimeRobot) and error alerts (Sentry), free plans | €0 | |
| **Total** | **≈ $8–12 / month** | Render would have been ≈ $61 |

**Keeping Railway cheap:**
- Usage alert at $10 and hard limit at $25 (DEPLOY.md step 9).
- The worker runs one process. The website runs two workers, enough for a few people at once.
- Railway's own volume backups are optional; the CRM's encrypted backups on B2 are the main protection.

## Backups stay small (step A10b, done)
- **The database** is dumped in full every night. It's small.
- **Each photo** is encrypted and stored **once**, when it's new, and never re-uploaded.

Backups stay about the size of the photo collection itself (≈ 30 GB after a year at the high end), which costs cents a month. Copying everything every night would have reached about 1 TB in a year at 50 patients a month.

## Not recommended
- **Photos on Railway storage instead of R2:** the 5 GB Hobby limit would fill within months, and R2 is free at this size.
- **No B2 (only Railway's volume backups):** one company's failure or one locked account could take everything. Medical records need the second, independent copy.

## Not needed
App Store or Play Store accounts (the CRM installs from the browser), SMS services, paid PDF services, CRM licences, separate SSL certificates (free and automatic through Railway).
