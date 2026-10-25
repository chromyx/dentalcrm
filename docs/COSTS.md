# What the app costs to run

These are estimates from October 2026, before tax. Prices change, so the final choice is confirmed with current prices at the deployment step.

## Free: no payment needed
| Item | Why it's free |
|---|---|
| Django, PostgreSQL, Redis, WeasyPrint, HTMX, Tailwind | Open-source software |
| Docker Desktop on your PC | Free for small businesses (under 250 employees and under $10M revenue) |
| HTTPS certificate | Included free by the hosting provider (Let's Encrypt) |
| Phone "app" | The CRM installs on the home screen as a web app (PWA). No App Store or Play Store fees. |
| Google Calendar API | Free. A normal Google account works. |
| Meta lead forms and ad-data API | Free. You only pay for the ads themselves, as now. |
| Uptime monitoring (alerts if the site goes down) | Free plan, e.g. UptimeRobot |
| Error alerts for the developer | Free plan, e.g. Sentry, configured to strip patient data |
| Private code repository (GitHub) | Free |
| Backup restore tests | Run on your PC in Docker, free |

## Required: monthly running costs
| Item | What it is | Estimated cost |
|---|---|---|
| App hosting | The server running the CRM, plus the background worker for reminders, sync and backups | €15–35 / month |
| Managed database | PostgreSQL run by the host, with its own daily snapshots | €15–25 / month |
| Redis | Small job queue for the background worker | €0–10 / month |
| Private file storage | Patient photos, X-rays, PDFs (EU region) | €1–10 / month (grows with files; ~€0.015 per GB) |
| Separate backup storage | Second copy at a different provider, encrypted | €1–5 / month |
| Domain name | e.g. `crm.dreamdentalclinic.com` (a subdomain is free if you already own the domain) | €10–20 / year |
| **Total** | | **≈ €45–85 / month + domain** |

**Recommendation:** Render (Frankfurt, EU) for the app, database and Redis, because it's the simplest to manage without technical knowledge. Use Cloudflare R2 (EU) for files and Backblaze B2 (EU) for backups. DigitalOcean (Frankfurt or Amsterdam) is a similar-priced alternative.
Not recommended: a cheap self-managed server (≈€5–10/month). Someone then has to do security updates and database maintenance by hand.

## Possibly needed later
| Item | When | Estimated cost |
|---|---|---|
| WhatsApp integration provider | Step 5.4, only if a compliant option fits | €0–50 / month, depending on provider. The CRM won't send messages, so Meta message fees should be about €0. |
| Staging copy of the app (to test updates before they go live) | Optional, once real patients are in | +€15–25 / month |
| Google Workspace (business email and calendar) | Only if you want the calendar under the clinic domain | ~€6–8 / user / month |
| Data-protection review | Before real patient data | One-off, depends on the consultant |
| More storage | As the photo archive grows | A few € per extra 100 GB |

## Not needed
App Store or Play Store developer accounts, SMS services, paid PDF services, paid CRM licences, separate SSL certificates.
