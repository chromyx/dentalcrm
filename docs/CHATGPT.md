# Working with ChatGPT Pro on this repo (owner, 2026-12-12)

Rule (CLAUDE.md): **one AI edits the repo at a time.** ChatGPT works on its own branch; Claude merges it after.

## 1. ChatGPT re-checks Claude's work (read only)

In ChatGPT: Settings → Connectors (Apps) → **GitHub** → connect, allow the repo `chromyx/dentalcrm`.
Then in a new chat (Pro model), paste:

```
You are reviewing a Django 5.2 dental clinic CRM in the GitHub repo chromyx/dentalcrm, branch develop.
Read CLAUDE.md first (project rules: money is Decimal with a currency, never float; every change audited;
private file storage only; EN/IT/SQ texts).
Review the newest commit on develop ("Klinika: other costs before Pagesa, final total as discount...").
Files: apps/clinic/forms.py, apps/clinic/services.py, apps/clinic/views.py, apps/finance/services.py,
apps/visits/models.py, static/js/clinic.js, templates/clinic/register.html.
Look for: wrong money totals or rounding, a discount that can go below zero, taxi/hotel money counted as a
doctor's earnings, things that break on a phone, missing tests. Do not rewrite code. List each problem with
the file, the line, and a one-sentence reason, most serious first. Say "nothing found" if so.
```

Send what it finds to Claude; Claude checks each point before changing anything.

## 2. ChatGPT makes the Kartela website cleaner (edits one file)

Use **Codex** (in ChatGPT: the Codex tab, connected to GitHub `chromyx/dentalcrm`). Paste:

```
Repo chromyx/dentalcrm. Work on a new branch called chatgpt/website. Change ONLY website/index.html
(one self-contained page, no build step, no new libraries, no external scripts).
Goal: make the Kartela website a little cleaner and calmer, not a redesign.
Keep: every text, price, the WhatsApp number +355683033333 and form, the company line in the footer
(Denilda Turhani, NIPT M11524019A, pa TVSH), the K logo, the brand colours and font from docs/brand/KARTELA.md
(navy #0F1D2E, dusty rose #C4A3A3, Inter).
Do: more white space, fewer borders and shadows, one clear button style, even spacing between sections,
headings in one size scale, the Klinika mock-up crisp, perfect on a 390 px phone and a 1280 px computer,
good contrast, alt texts on images.
Do not touch any other file. Open a pull request into develop with before/after screenshots at 390 and 1280 px.
```

When the pull request is open, tell Claude: "check ChatGPT's website PR". Claude reviews it, merges it into
`develop`, and the website goes live after the Redeploy of the website in Coolify.
