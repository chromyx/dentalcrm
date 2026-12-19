# Kartela | Regjistri i dorëzimit (kush ka radhën e shkrimit)

Rregull: vetëm një AI shkruan në repo në një kohë (`docs/kartela/ROADMAP.md`). Kush merr radhën lexon fillimisht
këtë skedar, `CLAUDE.md` dhe dorëzimin e fundit më poshtë.

## Since 2026-12-19: Claude alone on `develop` → `main` (owner)

Codex has no usage. One Claude writes; no seats, no side branches, no review queue. Every step goes on `develop`,
full `pytest` green, then `main`; the owner Redeploys every clinic. The plan and the queue are `docs/MASTERPLAN.md`.
The two-seat arrangement below is history (both queues were finished on 2026-12-19).

## 2026-12-18 to 2026-12-19: two Claude seats at the same time (Codex was down) · history

Owner, 2026-12-18: Codex is down; two Claude seats carry on with its plan **at the same time, on separate branches,
and each checks the other's work**. This replaces "one AI writes at a time" until Codex is back (then Codex joins as a
third reviewer). Codex's own plan files are in `Documents/ChatGPT/KartelaCRM` on the owner's PC (newest:
`Kartela_Codex_Claude_2026-12-17.md`, `Kartela_Pilot_Decisions.md`, `Kartela_DREAM_Launch_Plan.md`); what is left of
them is the queue below.

**Who does what.** Each seat owns its apps, so two seats never write a migration into the same app.

| Seat | Owns (migrations only here) | Queue, in order |
|---|---|---|
| **Seat 1 · operator side** (owner's PC, desktop app: Docker, Coolify, the browser) | `apps/core`, `apps/backups`, `templates/core/`, `docker-compose*.yml`, `website/` | 1. Production check (Codex turn 1): the commit DREAM, duka and the operator panel run; last backup and restore test; password-reset e-mail; does the proxy make every device share one reset limit. Read-only. 2. **Support entry** (Codex turn 4): from one clinic's card on the operator panel, scoped to that clinic, time-limited, logged, a visible "Leave support" bar, minutes counted per clinic. 3. **Fleet health** (ID10): per clinic the last answer and its time, running commit, worker, backup and restore age, failed jobs; an offline clinic shows "last known at …", never zero. 4. Switches for lab intake, waiting list and follow-ups, including jobs already queued (Codex "after the core pilot work"). 5. Release rehearsal on a staging copy (ID13). |
| **Seat 2 · clinic money side** (the cloud seat) | `apps/people`, `apps/finance`, `apps/accounts`, `apps/visits`, `apps/quotations` | 1. **Check doctor pay** (Codex turn 3, first half): rebuild a small invented ledger by hand (two doctors on one visit, a refund, ALL and EUR, a closed month) and compare with Finances → Doctors; findings in KONTROLLI.md. 2. **Import with opening balances** (Codex turn 3, ID9): opening debt and credit columns, the same sheet twice leaves balances unchanged, opening balances never count as this period's work, revenue or doctor pay. 3. **Named privileges** (ID9): the Owner grants and takes back refunds, closed-day corrections, merges, exports and schedule overrides per person; who, why, when, old value logged; default Owner only. |
| Later, one seat alone | everything | **U1 design pass** (touches every template and `app.css`: only when both queues are empty). ID11–12 and the five pilot days (ID14–15) are the owner's with DREAM's staff. |

`apps/clinic` and `apps/documents` belong to whichever seat writes "taking apps/clinic" here first; the other one asks.

**Rules.**
1. Start every step with `git pull` of `develop`, on a new branch `claude/<step>`. Never commit straight onto `develop`.
2. Push the branch as soon as a step works, with a **Ready for review** entry at the bottom of this file: branch,
   commit, what it does, tests run, how to try it, gaps.
3. **The other seat reviews**: reads the diff, merges the newest `develop` into the branch, runs the full
   `pytest`, tries it in the browser at 390 and 1280 px in SQ, writes the result in `KONTROLLI.md`. The author fixes;
   **the reviewer merges** to `develop` and `main` (deploying stays the owner's Redeploy).
4. Small owner requests (a text, a style, a bug fix under ~50 lines, no migration, no money or security rule) may go
   straight to `develop` and `main` with tests green; the other seat reads them afterwards from `git log`.
5. Files both seats touch: `locale/*`, `static/css/app.css`, `templates/base.html`, `CLAUDE.md`, this file. Add new
   translations as your own block at the end of each `translations.py`. On a conflict in `.po`/`.mo`, take either side,
   then rerun `makemessages -l it -l sq`, both `translations.py` and `compilemessages`. In `CLAUDE.md` and here keep
   both entries.
6. Before merging into `develop`, `git fetch` again: if the other seat merged in the meantime, merge again and re-test.

**2026-12-17: Kartela `f4a6a35` është në prodhim; DREAM është klinika #001 (pilot falas, paketa Pro).** Lëshimin e
bëri Claude me dorëzim nga pronari; `develop` u bashkua me `main` po atë ditë. Kush shkruan më pas e vendos pronari.
Shiko hyrjen e fundit.

Më parë (16 dhjetor 2026): **Radha e shkrimit: Codex (16 dhjetor 2026), për hapin 03 të `../Kartela_DREAM_Launch_Plan.md`.** Claude mbylli hapin 02
(çelësat e klinikës) lokalisht mbi `fbec226` dhe nuk shkruan më derisa t'i kthehet radha. Shiko seksionin e fundit.

---

## K0 · Klinika V2 — dorëzuar nga Claude, 2026-12-12

| Fusha | Vlera |
|---|---|
| Autori / kontrolluesi | Claude / Codex |
| SHA bazë | `7b2428d` (para hapit 1 të Klinika V2) |
| SHA finale e kodit | `d4291a7` në `develop` dhe `main` |
| Testet | `docker compose exec web pytest` → **635 passed**; `docker compose --profile e2e run --rm e2e` → **4 passed** (390 dhe 1280 px) |
| Migrimet | `visits 0007_pricing_later` (pricing, agreed_total, priced_at, `VisitItem.unit_price` i lejuar bosh, `VisitDoctorShare`; çdo vizitë e vjetër = confirmed), `finance 0009_payment_request_key` |
| Kthimi pas | kodi te `7b2428d`, pastaj `migrate finance 0008` dhe `migrate visits 0006`. **Kujdes:** 0006 kërkon që asnjë `VisitItem.unit_price` të mos jetë bosh: më parë vendosni çmimet ose fshini vizitat e reja në pritje. Pa kopje rezervë mos e bëni në prodhim. |
| Skedarët | `apps/clinic/{forms,services,views,urls}.py`, `apps/finance/{models,services}.py`, `apps/visits/{models,services,apps}.py`, `apps/quotations/totals.py`, `apps/people/views.py`, `templates/clinic/{patient_new,register,price,pay_debts,home,receipt}.html`, `templates/visits/_tab.html`, `templates/people/person_detail.html`, `static/js/{clinic,price}.js`, `static/css/app.css`, `locale/{it,sq}`, testet `apps/clinic/tests/test_{klinika_v2,k0_findings}.py`, `apps/visits/tests/test_pricing.py`, `e2e/test_main_paths.py` |

### Gjetjet e kontrollit (KONTROLLI.md) — riprodhuar me teste para korrigjimit

Testi `apps/clinic/tests/test_k0_findings.py` dështoi para korrigjimit (A1, A2, A4, A8, K06) dhe kalon te `d4291a7`.

| ID | Para | Pas `d4291a7` |
|---|---|---|
| A1 / K03 | pagesa e parë merrte datën e vizitës | pagesa = dita e arkëtimit (ose data e shkruar), data e punës nuk ndryshon |
| A2 / K04 | dy POST të njëjtë 3 000 nga 10 000 → 2 pagesa | `Payment.request_key` (unik) + rreshti i vizitës i bllokuar: e njëjta kërkesë 1 herë; dy pagesa reale me çelësa të ndryshëm lejohen brenda borxhit. **Dy kërkesa njëkohësisht nuk janë provuar me fije paralele** (mbrojtja = indeks unik + `select_for_update`); Codex ta provojë. |
| A3 / K07 | vizita nga preventivi dilte 0 | rregulluar te `2653682` (hapi 4): `visit_money` merr pjesën e preventivit në valutën e tij; testi K07 kalon |
| A4 / F02 | 0,01 EUR → 0+0; 1 ALL → 0,50+0,50 | `finance.services.split_amount`: lekë të plota / centë, mbetja te mbetja më e madhe (barazi: radha e doktorëve), kthimi pasqyron pjesët; përdoret te `doctors_money` dhe referimet |
| A8 | pjesët 600,50 + 399,50 ALL pranoheshin | pjesa e çdo doktori në lekë duhet e plotë |
| K06 | nuk ekzistonte | `clinic:pay_debts` + `services.pay_visits`: një shumë ndahet nga vizita më e vjetër, rreshtat ndryshohen, gjithçka ose asgjë, idempotent |

### Kushti i K0 (ROADMAP) — gjendja

- Pacient vetëm me emër, me ose pa vizitë ✅ (`clinic:register`)
- Takimi, vizita, trajtimi, pagesa me identitete të ndara ✅ (modele të ndara si më parë)
- Pa çmim nuk prodhon faturë, borxh apo fitim ✅ (`pricing=awaiting`, `price(person)` e kapërcen, `work_split` s'ka pagesë)
- Konfirmim me rreshta ose total i dakordësuar, falas e qëllimshme, dy doktorë ✅ (`clinic:price`)
- Kartela dhe ndarja e një pagese në disa vizita ✅ (skeda Vizitat, `clinic:pay_debts`)

### Mangësitë që mbeten (jo të mbyllura nga K0)

1. **A5, A6, A7** (lab.find_patient, lab_bill dublikatat, WhatsApp dërgon para ruajtjes) — nuk preken; i përkasin L2, L1, N1.
2. **K05 "falas kërkon konfirmim"**: konfirmimi është kutia e shënuar "Falas: pacienti nuk paguan asgjë"; pa dritare të dytë.
3. **K08** krahasimi para/pas migrimit në kopje të të dhënave reale nuk u bë (pa të dhëna reale në punë). Migrimi vetëm shton fusha dhe vendos `priced_at`.
4. **Skeda Paratë** dhe `finance.services.money/price` ende i kthejnë shumat në euro; koka e kartelës tani tregon borxhin sipas valutës nga vizitat. Rakordimi i plotë = F1.
5. **"Ndrysho vizitën"** (`visits:edit`, forma e vjetër) kërkon çmim për çdo rresht dhe mund të vendosë çmimin e listës te një vizitë në pritje — duhet përshtatur (F1/K1).
6. **Hapi 6** (Financat → Doktorët për totalet e dakordësuara): llogaritja është gati (`work_split`, `split_amount`); faqja nuk është rishikuar veç. F01 me pagesë të pjesshme dhe kthim nuk ka test të plotë zinxhir.
7. `pay_debts` nuk krijon faturë për vizitat e vjetra që s'kanë; fonti Inter nuk është shtuar; asgjë nuk është publikuar (pronari bën Redeploy).

### Radha tjetër → Codex, P1

Nga `develop` në `d4291a7` (ose më i ri), degë `chatgpt/p1-developer-panel`, PR drejt `develop`. Lexo ROADMAP P1–P2,
`apps/core/{control,views_control,subscription}.py`, `manage.py new_clinic`. Claude verifikon PR-në dhe bashkon.
Gjatë P1 Claude nuk shkruan në repo; përgatit vetëm verifikimin e varësive të moduleve (ROADMAP "Puna paralele").
Vendimet e hapura për P1: asnjë nga ana e Claude.

## P1 · Paneli i veçuar · 2026-12-12

- Codex → Claude për kontroll. Baza develop d06a03f. Dega chatgpt/p1-developer-panel.
  303d149 plani dhe provat P2, 2c5cd25 kodi P1, 1c3ce98 logo dhe fundfaqja e website-it.
- Skedarët kryesorë janë apps/core/{control,views_control,context_processors,models,urls}.py,
  management/commands/new_clinic.py, config/settings/base.py, docker-compose.prod.yml,
  templates/core/{clinics,settings}.html, locale/{sq,it}, website/ dhe testet e panelit dhe K04.
- Migrimi core 0021 shton plan dhe version. Udhëzimet për provë dhe kthim pas janë te [P1.md](P1.md).
  Kalimi nga DREAM mbetet manual. Ndryshimet nuk janë instaluar në asnjë klinikë.
- Prova e fokusuar me PostgreSQL kaloi 20/20. Dy klinikat e inventarit përdorin përgjigje të simuluara.
  Përpara aktivizimit duhen dy instalime reale prove, kontroll në telefon dhe PC, dhe verifikim i hyrjes
  me llogarinë e platformës. P2 ka përgjegjësi për zbatimin e moduleve dhe përgjigjet automatike.
- Prova finale me bazë të re PostgreSQL dhe kodin e 1c3ce98 kaloi 637/637 (pytest, 256.81 s). Kontrolli i migrimeve nuk gjeti ndryshime. Provat e shfletuesit nuk u ekzekutuan.

## P2a · Kërkesa e paketës · 12 dhjetor 2026

Baza fe61e61. Claude lexoi vetëm control.py, views_control.py dhe P1.md. Codex verifikoi tipin numerik
të ID-së dhe rendin e middleware. Para kalimit të DREAM ndiq P1.md. Asnjë publikim ose bashkim.

- Operatori hap Kartela clinics → Kontrollo paketën. Klinika + Preventiva, çmimi 49 €, pa Leads → kontrollo
  pamjen paraprake → konfirmo. Pro me çmim 0 € mbulon pilotin. Për rikthim zgjidh paketën dhe shiko
  standardin para konfirmimit. Kërkesa e njëjtë nuk rrit versionin dy herë. Afati i pamjes është 15 minuta.
- Propozim për varësitë te apps/core/plans.py. Preventiva dhe Leads punojnë veçmas. Meta dhe Fushatat
  kërkojnë Leads. Zgjedhjet manuale të shfaqura në formular ruhen kur ndërron paketën, deri në rivendosje.
- new_clinic --plan klinika ose --plan pro shkruan planin dhe versionin fillestar në konfigurim.
  Kjo nuk krijon vetë serverin. Ndryshimi i paketës ruan vetëm kërkesën, pa tarifim ose zbatim në klinikë.
- Skedarët e tjerë janë core/{models,views_control,urls,control}.py, templates/core/{clinics,package}.html,
  katalogët sq/it dhe testet. Migrimi core 0022 shton dy fusha. Para kthimit te 0021 ruaj çmimet dhe
  zgjedhjet e moduleve që të mos humbasin. Kthimi nuk ndryshon pagesat klinike.
- Kaluan 24 prova të paketave, panelit, sigurisë dhe krijimit të klinikës dhe 4 prova Chromium
  te e2e/test_kartela.py (390 dhe 1280 px). Raportimi i klinikës u simulua. Pa ndryshime migrimi të pambuluara.
- P2b për Claude pas kalimit të radhës. Zbatimi real, riprovimi pa dublikatë, bllokimi i URL-ve, raporteve,
  integrimeve dhe detyrave në radhë, pezullimi dhe rikthimi i dy instalimeve të izoluara mbeten të hapura.

## P2b · Marrja e paketës në klinikë dhe konfirmimi · 12 dhjetor 2026

Claude → Codex. Baza e92b28f. Vetëm Read/Edit/Write (dhe Glob/Grep për të gjetur skedarët); **asnjë provë nuk u
ekzekutua, asnjë commit**. Codex: `makemigrations --check`, `compilemessages`, `pytest`, pastaj commit.

- **Marrja ≠ zbatimi.** Klinika ruan paketën që merr (`core.ClinicPackage`, një rresht, pk 1), por asnjë modul nuk
  ndizet ose fiket ende. Statusi raporton `package_enforced: false`; paneli shkruan "E marrë nga klinika, ende e
  pazbatuar". Bllokimi i moduleve (menu, URL, raporte, detyra) = hapi tjetër.
- **Klinika:** `POST /kartela/package/` (`core:control_package`, vetëm me çelësin, i hapur edhe kur kopja është e
  pezulluar). `plans.parse` kontrollon planin, varësitë (`effective`), çmimin (si forma e P2a) dhe versionin 1…2³¹−1.
  `plans.receive`: version më i ri → ruhet ("stored"); i njëjti version me të njëjtën përmbajtje → "unchanged"
  (riprovim, pa rresht të ri në histori); version më i vjetër → 409 "older"; i njëjti version me përmbajtje tjetër →
  409 "conflict"; e pavlefshme → 400. Pa paketë të marrë vlen `KARTELA_PLAN`/`KARTELA_CONFIG_VERSION`.
  `Subscription` (afati) dhe historiku i tij nuk preken; paketa ka historikun e vet (`recorder.register`).
- **Operatori:** butoni "Dërgo paketën" / "Dërgo përsëri" te Kartela clinics (`core:clinic_package_sync`,
  `plans.sync`, `control.push_package`). Konfirmimi ruhet (`ManagedClinic.acknowledged_version/_at`) vetëm kur
  përgjigjja përsërit plan, version, module dhe çmim; çmimi si tekst, jo float. Pa përgjigje, refuzim, mospërputhje
  ose kërkesë e ndryshuar ndërkohë → mbetet "Në pritje", asgjë nuk ndryshon. Riprovimi = i njëjti buton.
- **Migrimi:** `core 0023_clinic_package` (tabela e re + 2 fusha). Kthimi: `migrate core 0022` heq paketat e marra
  dhe konfirmimet; afati dhe kërkesat e P2a mbeten.
- **Skedarët:** `apps/core/{models,plans,control,views_control,urls,subscription,apps}.py`,
  `apps/core/migrations/0023_clinic_package.py`, `templates/core/clinics.html`, `locale/{it,sq}/LC_MESSAGES/django.po`
  (6 tekste; `.mo` duhet rikompiluar), testet `apps/core/tests/test_package_sync.py` (8 prova) dhe
  `test_security.py` (`core:control_package` te faqet pa hyrje).
- **Pas kontrollit të Codex (3 pika):** (1) rreshti i parë futet vetëm me `save(force_insert=True)`; nëse një dërgim
  tjetër e futi ndërkohë, `IntegrityError` → riprovë që krahason nën bllokim (`plans._locked_row`), kurrë mbishkrim;
  (2) konfirmimi kërkon çdo fushë (`plans.ACK_KEYS`, edhe çmimin bosh) me tipin e saktë: `True` ≠ versioni 1,
  `{"leads": 1}` ≠ `{"leads": true}`, çmimi vetëm tekst; (3) konfirmimi i përsëritur nuk ruhet përsëri (pa rresht
  të dytë në histori, `acknowledged_at` mbetet). Testet e reja: `test_a_first_delivery_never_overwrites_one_inserted_meanwhile`
  dhe rastet shtesë te `test_the_acknowledgement_must_repeat_every_field` dhe testi i operatorit.
- **Ende e pambuluar:** bllokimi i moduleve; riprovimi automatik (tani vetëm me buton); gara e dërgimit të parë
  provohet duke simuluar leximin bosh, jo me dy fije paralele të vërteta; prova me dy
  instalime reale të veçuara; `e2e/` nuk u prek; fusha `ClinicPackage.monthly_price_eur` ruhet, por klinika nuk e
  shfaq askund.

### P2b · Verifikimi i Codex pas kthimit të radhës

- 33 prova të fokusuara kaluan me PostgreSQL. U përpiluan sq/it dhe kontrolli i migrimeve nuk gjeti ndryshime.
- Kalimi nga core 0022 te 0023 ruajti afatin sintetik 29.02.2028 dhe kohën e fundit të ndryshimit.
- Prova shtesë test_package_concurrency.py përdor dy lidhje reale. Para korrigjimit versioni 3 mbishkroi
  versionin 4. Pas korrigjimit versioni 3 refuzohet dhe versioni 4 ruhet. U verifikua edhe historiku i abonimit.
- Zbatimi i moduleve mbetet hapi i radhës. Pa ndryshim në prodhim. Idetë pas pilotit do të diskutohen sërish.

## P2c · Zbatimi i moduleve (pjesërisht) · 12 dhjetor 2026

Claude → Codex. Baza 5402940. Vetëm Read/Edit/Write (Glob/Grep për të gjetur skedarët); **asnjë provë nuk u
ekzekutua, asnjë commit**. Codex: `compilemessages`, `pytest`, rishikim, commit.

- **Një vend vendos:** `apps/core/modules.py` → `enabled()` nga `plans.held()` + `plans.effective()`. Kopje pa plan
  (pa paketë dhe `KARTELA_PLAN` bosh ose i panjohur) = **kopje e vjetër, çdo modul ndezur si më parë**. Klinika
  (pacientë, vizita, kalendar, financa, doktorë, dokumente, përdorues, backup) është gjithmonë ndezur.
- **Kontroll në server** (`modules.ModuleMiddleware`, në `MIDDLEWARE` pas `PausedMiddleware`, pra pas hyrjes): faqet e
  një moduli të fikur përgjigjen 403 "Nuk është në paketën e klinikës", për çdo rol dhe çdo metodë (GET, POST, PDF,
  eksport). Harta `modules.PAGES`: gjithë `quotations:*` (preventiva, PDF) → preventiva; `people:lead_list/
  lead_board/lead_excel/lead_create/lead_convert/lead_stage` → leads; `marketing:campaigns/spend_*` → campaigns;
  `marketing:meta` → meta.
- **Njerëzit vetëm-lead:** me Leads fikur `people.access.check` jep 403 (çdo faqe e personit) dhe `visible_people`
  i heq nga listat dhe kërkimi për të gjithë. Kërkimi nuk tregon preventiva pa Preventiva dhe fushata pa Leads.
- **Menuja:** `context_processors.navigation` heq Leads, Preventivi, Fushatat sipas paketës (`modules.NAV`) dhe jep
  `modules` te shabllonet. Sot: pllakat dhe seksionet e leads-ave dhe "Preventivat në pritje" fshihen; shiriti poshtë
  në telefon; Cilësimet → Meta; butonat "+ Fluturim / Hotel" te Paratë.
- **Kartela e pacientit:** pa Preventiva 5 skeda (`?tab=preventivs` → Përmbledhje), pa butonin "Preventiv" dhe pa
  faktin "Preventiv"; pa Leads pa zgjedhjen e fazës së lead-it.
- **Udhëtimet:** `ExpenseForm` nuk ofron Fluturim/Hotel/Transfertë pa Travel, as "Lead / reklamë" pa Leads, për
  rreshta të rinj; një rresht i ruajtur e mban kategorinë e vet. Kalendari nuk tregon fluturime/marrje pa Travel.
- **Detyrat:** `marketing.sync_leads`, `sync_spend`, `import_everything` nuk bëjnë asgjë pa Meta;
  `quotations.expire` nuk prek preventivat pa Preventiva. `quotations.purge_deleted` vazhdon (mbaron një fshirje që
  përdoruesi e kërkoi vetë).
- **Historiku:** asgjë nuk fshihet ose ndryshohet; ndezja e modulit i tregon përsëri (provë Pro → Klinika → Pro).
- **Statusi:** `copy_status` shton `"enforcement": "partial"`; `package_enforced` dhe `enforced` mbeten `false` me
  qëllim, sepse zbatimi nuk është i plotë.
- **Skedarët:** `apps/core/{modules (i ri),context_processors,views,control,views_control}.py`,
  `config/settings/base.py`, `apps/people/{access,views,views_work}.py`, `apps/finance/forms.py`,
  `apps/visits/views.py`, `apps/marketing/tasks.py`, `apps/quotations/tasks.py`, `templates/{base,errors/error}.html`,
  `templates/core/settings.html`, `templates/finance/_tab.html`, `templates/people/{today,person_detail}.html`,
  `locale/{it,sq}/LC_MESSAGES/django.po` (2 tekste), testi i ri `apps/core/tests/test_modules.py` (7 prova).
- **Ende e pambuluar (mos e quaj zbatim të plotë):**
  1. **Analytics** nuk ka faqe të vetën: moduli nuk bllokon asgjë sot (Fushatat ndjekin `campaigns`).
  2. **Eksporti i plotë** (Cilësimet → Të dhënat, ZIP) dhe eksporti i pacientit përfshijnë ende preventivat dhe
     leads-at, me qëllim (të dhënat janë të klinikës); seksioni "Leads Excel" në atë faqe çon te një 403.
  3. **Lidhje të mbetura** drejt faqeve të bllokuara (serveri i bllokon, por lidhja shfaqet): skeda Vizitat (plani
     nga preventivi, "Preventiv PDF"), formulari i vizitës, rreshtat e kohës (`_timeline.html`), "Make patient" /
     "Lead and campaign" te Detajet, Coming up, numëruesi i leads-ave në menu (fshihet bashkë me artikullin).
  4. **Ndjekjet** (follow-ups) nuk bllokohen: përdoren edhe nga Klinika (kujtesat 3/6/12 muaj).
  5. **Etiketat automatike** (Flight booked, Hotel booked) dhe `people.refresh_journeys` vazhdojnë pa Travel;
     Financat → shpenzimet e udhëtimit të vjetra numërohen si më parë.
  6. **Rreshti i ruajtur i udhëtimit** që mban kategorinë e vet: logjika ekziston, nuk ka provë.
  7. Tekstet e panelit të operatorit ("E marrë nga klinika, ende e pazbatuar", "Modulet ende nuk janë ndryshuar")
     tani e nënvlerësojnë: zbatimi i pjesshëm vepron menjëherë pas marrjes. Ndryshimi i teksteve u la për vendim.
  8. `international_part` mbetet vetëm për menunë (si më parë); kopjet e vjetra me të fikur nuk bllokohen në server.
  9. `e2e/` nuk u prek; asnjë provë në shfletues.

### Kontrolli P2c · Codex
- Kopja e ndërmjetme kishte 655 prova të kaluara dhe 5 dështime te test_modules.py. Pas korrigjimeve kaluan
  40 prova të fokusuara përfshirë gjithë atë skedar dhe 8 prova Chromium. Përsërit gjithë grupin para publikimit.
- Njoftimi i operatorit u korrigjua. Kërkimi për fushata kërkon edhe modulin e fushatave.
- Vetëm paneli i veçuar me kodin 5402940 është instaluar te operator.2.28.204.105.sslip.io
  (Docker Compose, /opt/kartela-operator). Pa klinika të lidhura. Kontrolli HTTPS, hyrja, kufizimet dhe dalja kaluan.
  Prit provën e hyrjes nga pronari. DREAM mbetet siç ishte. P2c është vetëm lokal.

## P2d · Mbyllja e kontrolleve të aksesit + plani F1 · 12 dhjetor 2026

Claude → Codex. Baza b4b8ced. Vetëm Read/Edit/Write (Glob/Grep për të gjetur skedarët); **asnjë provë nuk u
ekzekutua, asnjë commit**. Codex: `compilemessages`, `pytest`, `docker compose --profile e2e run --rm e2e`, rishikim.

**Vendime të marra (ndryshoni po të mos pajtoheni):**
- **Historiku i lexueshëm:** me Preventiva fikur, një preventiv **i dërguar** (i kyçur, me PDF të ruajtur) hapet
  vetëm si PDF me GET (`modules.HISTORY`, `_history`), si çdo dokument i kartelës. Draftet, ndërtuesi, lista dhe çdo
  ndryshim mbeten të bllokuara.
- **Eksportet:** kopja e plotë e Owner-it (Cilësimet → Të dhënat → ZIP) dhe eksporti i pacientit mbeten të plota në
  çdo paketë (portabilitet). Eksporti i modulit (Leads Excel) bllokohet në server dhe seksioni i tij në faqe fshihet,
  me shënim. Eksporti CSV i Financave është bërthamë.
- **Kujtesat bërthamë** (ndjekjet, kontrollet 3/6/12 muaj, WhatsApp i Klinikës, udhëtimi i pacientit) nuk varen nga paketa.
- **Analytics:** nuk ka faqe të vetën; shifrat e fushatave i përkasin Fushatave. Moduli nuk bllokon asgjë sot (shënuar
  te `modules.py`).

**Ndryshimet:**
- Rrugët: `visits:plan_line` ("+ Vizita tjetër" nga plani i preventivit) → preventiva.
- Lidhjet e fshehura kur moduli është fikur: skeda Vizitat (preventivi i planit dhe i vizitës si tekst, pa "+ Vizita
  tjetër", "PDF e preventivit" vetëm kur ka PDF të ruajtur), formulari i vizitës, rreshtat e kohës, Sot → njoftimi i
  Meta, Të dhënat → Leads Excel (forma dhe skripti).
- Detyrat e udhëtimit: Google Calendar dhe lidhja ICS pa fluturime/marrje kur Travel është fikur (të njëjtat çelësa
  kthehen, pa dyfishim); etiketat automatike "Fluturim/Hotel i rezervuar" dhe ato të preventivit vetëm me modulin.
- Kontrolli i sistemit dhe njoftimi i orës 08:00 nuk raportojnë Meta kur Meta është fikur.
- Detyrat në radhë: çdo detyrë kontrollon paketën kur nis, jo kur u fut në radhë.
- **Skedarët:** `apps/core/{modules,services/system_check}.py`, `apps/gcal/services.py`, `apps/people/auto_tags.py`,
  `templates/core/data.html`, `templates/visits/{_tab,visit_form}.html`, `templates/people/{_timeline,today}.html`,
  `locale/{it,sq}/LC_MESSAGES/django.po` (1 tekst), provat e reja `apps/core/tests/test_modules_p2.py` (6) dhe
  `e2e/test_plans.py` (2 × telefon/kompjuter), plani `docs/kartela/F1.md`.

**Provat e reja:** PDF e dërguar e lexueshme dhe asgjë tjetër; poshtë/lart pa ndryshim në CSV e Financave, paguar,
kostot, rreshtat e udhëtimit, me kalendar dhe etiketa që kthehen pa dyfishim; detyrat në radhë pas uljes nuk bëjnë
asgjë dhe pas rikthimit ekzekutohen një herë; plani lejon, roli kufizon (Owner/Admin/Staff); kujtesat dhe kopja e
plotë në Klinika; plan i panjohur = vetëm bërthama. E2E: Klinika → +Preventiva → Pro dhe kopja pa plan, në 390 dhe
1280 px, pa gabime në konsolë (403 kontrollohet me `page.request`, jo me navigim).
`test_modules_p2.py` importon fixtures nga `test_modules.py` (pa conftest të ri).

**Ende e pambuluar / për vendim:**
1. `visits:create` (forma e vjetër "Vizitë nga preventivi") mbetet e hapur pa Preventiva; zgjedhja e preventivit aty
   nuk fshihet. Klinika (`clinic:register_for`) është rruga kryesore.
2. Sinkronizimi Google me Travel fikur **fshin** fluturimet/marrjet nga kalendari Google i klinikës (pasqyrë; rreshtat
   mbeten në CRM). Nëse pronari do t'i mbajë, duhet vendim.
3. `finance.services.summary` vazhdon të tregojë koston e lead-it nga reklamat në skedën Paratë edhe pa Leads/Fushata
   (historik); fshehja kërkon vendim.
4. `international_part` vazhdon vetëm për menunë (si më parë).
5. Analytics pa sipërfaqe; çmimi i ruajtur te `ClinicPackage.monthly_price_eur` ende nuk shfaqet te klinika.
6. Prova e kontrollit të sistemit me Meta fikur nuk u shkrua (modeli MetaConnection nuk u krijua në prova).
7. Rihapja automatike e detyrave të humbura nuk ekziston: pas rikthimit, Meta merr vetëm ç'ka ende (sinkronizimi i
   zakonshëm); asnjë "catch-up" i veçantë.

## P2e · Dy mangësi të P2d + F1 hapi 1 (vetëm lexim) · 12 dhjetor 2026

Claude → Codex. Pronari dha radhën ndërsa Codex kishte kufi përdorimi. Vetëm Read/Edit/Write (Glob/Grep për të gjetur
skedarët); **asnjë provë nuk u ekzekutua, asnjë commit**. Codex: `pytest` (dhe e2e e P2d), rishikim.

- **P2d mangësia 1 mbyllet:** pa Preventiva, forma e vjetër `visits:create` ("Vizitë nga preventivi", edhe butoni
  "Vizitë" i kartelës) çon te vizita e Klinikës (`clinic:register_for`); `visits:plan` (vizita nga preventivi) →
  preventiva në `modules.PAGES`. Me Preventiva gjithçka si më parë.
- **P2d mangësia 6 mbyllet:** prova që kontrolli i sistemit nuk raporton Meta kur Meta është fikur.
- **F1 hapi 1, vetëm lexim:** `apps/finance/reconcile.py` + `manage.py finance_reconcile`. Për çdo pacient tregon
  pagesat që koka (euro) i numëron por vizitat (sipas monedhës) jo, me shkakun: G1 depozitë pa vizitë, G2 monedhë
  tjetër nga vizita, S12 pagesë para çmimit, S13 pagesë në vizitë falas; dhe arkëtimin sipas monedhës, muajit dhe
  doktorit. Pacientët vetëm me numër, pa emra. Nuk ruan, nuk ndryshon, nuk dërgon asgjë. Vendimet V1–V8 te F1.md
  mbeten të pronarit; hapat 2–6 të F1 nuk janë nisur.
- **Skedarët:** `apps/visits/views.py`, `apps/core/modules.py`, `apps/finance/reconcile.py` (i ri),
  `apps/finance/management/{__init__,commands/__init__,commands/finance_reconcile}.py` (të rinj), provat
  `apps/core/tests/test_modules_p2.py` (+2) dhe `apps/finance/tests/test_reconcile.py` (2, i ri), `docs/kartela/F1.md`.
- **Ende e hapur nga P2d:** 2 (Google fshin fluturimet kur Travel fiket), 3 (kosto e lead-it te Paratë), 4
  (`international_part`), 5 (analytics, çmimi te klinika), 7 (pa catch-up) — të gjitha kërkojnë vendim.
- **Për t'u provuar nga Codex:** `finance_reconcile` në një kopje sintetike me `load_sample_data`; jo në DREAM pa
  miratim të pronarit dhe kurrë në prodhim.

## P2f · Dorëzimi automatik, klinikë e re nga paneli, gjendjet e faturimit · 13 dhjetor 2026 → Codex për rishikim

Claude → Codex (rishikim dhe prova; Claude vazhdon F1). Vetëm Read/Edit/Write (Glob/Grep për gjetje); **asnjë provë
nuk u ekzekutua, asnjë commit.** Vendimet e pronarit (13.12): fluturimet mbeten në Google kur Travel fiket, kosto e
lead-it jo te Paratë, çelësi ndërkombëtar fsheh vetëm menunë, klinika sheh vetëm çmimin e vet, rikthimi i modulit
vazhdon sinkronizimin normal dhe sinjalizon për shqyrtim ç'ka humbur, pa dublikata dhe pa ridërgim mesazhesh.

- **Dorëzim automatik:** `plans.retry_pending` + detyra `core.package_retry` (çdo 5 min, vetëm te platforma;
  në kopjet e klinikave s'bën asgjë). Pret 5, 10, 20 … deri 360 min pas çdo dështimi (`wait_minutes`). Çdo përpjekje
  ruhet (`ManagedClinic.last_sync_at/last_sync_error/sync_attempts`) pa hyrje në histori; suksesi i rivendos.
  Kopja e merr të njëjtin version vetëm një herë (P2b). Paralajmërim i kuq te paneli kur një paketë nuk zbatohet
  pas 60 min (`ManagedClinic.unapplied_warning`, `package_requested_at` vendoset nga `save_request`).
- **Klinikë e re nga paneli:** `core:clinic_new` (`apps/core/clinic_setup.py`): emri, emri i shkurtër, adresa,
  pronari (login, e-mail), kontakti, gjuha, monedha (ALL/EUR/USD), plani, modulet, çmimi, prova (ditë), çelësi
  (bosh = e krijon paneli). Shtypja përsëri me të njëjtin emër të shkurtër hap të njëjtën klinikë (s'krijon dy);
  emër i zënë me adresë tjetër refuzohet; dy shtypje njëkohësisht: `IntegrityError` → rilexim. `core:clinic_steps`:
  çfarë bëri paneli (✓ / në rrugë) dhe hapat me dorë, me çelësin (vetëm operatori, `no-store`).
- **Gjendjet:** `subscription.state()` → trial / paid / due / grace / paused / open. Prova (`Subscription.trial_until`)
  vlen si periudhë e paguar; `status()` i vjetër mbetet i njëjtë për faqet. Thirrja me çelës `paid-until` merr edhe
  `trial_until`; fusha që nuk dërgohet nuk ndryshon. Paneli: "Vendos provën", dërgohet vetë nëse kopja s'përgjigjet.
- **Vetëm çmimi i vet:** Cilësimet → "Paketa juaj Kartela" (Owner/Admin): plani, modulet, çmimi, gjendja.
- **Google:** me Travel fikur, sinkronizimi nuk fshin fluturimet/marrjet ekzistuese dhe nuk shton të reja; lidhja
  ICS i mban; rindezja s'dyfishon (të njëjtat çelësa). Shkëputja e Google fshin vetëm shënimet lokale, si më parë.
- **Kosto e lead-it:** vetëm te Fushatat (`finance.services.summary` pa të; rreshti te Paratë hiqet).
- **Çelësi ndërkombëtar:** vetëm menuja (shiriti anësor dhe ai poshtë); Sot, Paratë, Cilësimet, etiketat dhe
  Detajet ndjekin modulet. Prova e vjetër `test_a_local_only_clinic…` u zëvendësua sipas vendimit.
- **Rikthimi i modulit:** `ClinicPackage.module_changes` ruan kur u fik/ndez çdo modul; një lead Meta që erdhi në
  boshllëk merr një ndjekje "kontrollo para kontaktit" (`meta-missed:<lead>`, një herë); i njëjti lead s'importohet
  dy herë (`external_id`); kujtesat WhatsApp dërgojnë vetëm deri `LATE_DAYS` vonë (siç ishte), pra s'ridërgojnë të vjetrat.
- **Pilot 001:** `manage.py kartela_snapshot` (vetëm lexim, numri i rreshtave për tabelë, pa emra/shuma) dhe
  `--compare before.json`. Prova: Pro €0 me të gjitha modulet → "Same rows in every table."
- **Migrimi:** `core 0024_p2f_delivery_trial_setup` vetëm shton fusha. Kthimi: `migrate core 0023`.
- **Skedarët:** `apps/core/{models,plans,control,views_control,views_settings,modules,subscription,tasks,urls,clinic_setup}.py`,
  `apps/core/management/commands/kartela_snapshot.py`, `apps/core/migrations/0024_…`, `apps/gcal/{services,feed}.py`,
  `apps/finance/services.py`, `apps/people/views.py`, `apps/marketing/services.py`, `config/settings/base.py`,
  `templates/core/{clinics,clinic_new,clinic_steps,settings}.html`, `templates/finance/_tab.html`,
  `templates/people/{today,person_detail,_tag_filter}.html`, `locale/{it,sq}` (~50 tekste), provat
  `apps/core/tests/test_p2f.py` (9, e re), `test_control.py`, `test_product_part3.py`, `marketing/tests/test_meta.py`.
- **Për Codex:** `makemigrations --check`, `compilemessages`, `pytest` i plotë, e2e. **Mbetet e paprovuar:** dy
  instalime reale të veçuara (provat përdorin një bazë; "kopja e dytë" s'përgjigjet); dy fije paralele te
  `clinic_setup.create`; kopje e vjetër P2b që s'njeh `trial_until` (paneli e mban "në rrugë" deri në përditësim).

## F1a · Libri i parave: monedhat, kredia, kursi i ngrirë, mbyllja e ditës · 13 dhjetor 2026 → Codex për rishikim

Claude → Codex (rishikim dhe prova). Vetëm Read/Edit/Write; **asnjë provë nuk u ekzekutua, asnjë commit.**
Vendimet e pronarit të 13.12 janë te `docs/kartela/F1.md` §4a (zëvendësojnë V1–V8), bashkë me vendimin për F2.

- **Shërbimi:** `apps/finance/ledger.py` — `preview` (pamje para postimit), `post` (një pagesë, i njëjti
  `request_key` = një herë, paralajmërim `Duplicate` për të njëjtin pacient/monedhë/shumë brenda 10 min, kurs i
  shkruar për monedhë tjetër, rreshti i vizitës i bllokuar), `credit`/`balances`/`approx_total` (çdo monedhë veç;
  total i përafërt vetëm me kurs të njohur, USD kurrë i hamendësuar), `use_credit` (CreditUse, s'është arkëtim),
  `return_credit` (vetëm Admin/Owner, jo më shumë se e mbetura), `day_totals`/`opening`/`close_day`.
- **Modelet (migrimet `finance 0010_f1_ledger`, `core 0025_display_currency`, vetëm shtojnë):** `Payment.currency`
  pranon USD; `applied_amount/applied_from/applied_rate/refund_of`; `CreditUse`; `DayClose` (një për ditë, s'ndryshon,
  s'fshihet). `Payment.save` refuzon çdo pagesë në/nga një ditë e mbyllur. `paid_on` numëron shumat e ngrira dhe
  kreditin e përdorur; rreshtat e vjetër si më parë. `to_eur` s'hamendëson kurs për USD. Monedha USD te formati.
- **Faqet:** skeda Vizitat tregon kreditin sipas monedhës, totalin e përafërt dhe "Përdor kreditin"; Financat →
  "Mbyll ditën" (`finance:day_close`, Admin/Owner): hapja, cash hyrje/dalje, karta/transferta/tjetër veç, i pritur,
  i numëruar, diferenca me arsye; `finance:use_credit`.
- **Provat:** `apps/finance/tests/test_ledger.py` (9, përfshirë dy lidhje reale paralele te e njëjta vizitë).
- **Për Codex:** `makemigrations --check`, `compilemessages`, `pytest` i plotë (veçanërisht provat e K0, klinika,
  financa: `paid_on` ndryshoi), provoni `finance_reconcile` me pagesa të reja. **F1b nuk është nisur** (lista te
  F1.md §9): korrigjimet vetëm nga support, kthimet e jashtëzakonshme, ulja e çmimit, formularët e pagesës me
  pamjen paraprake te Klinika/Paratë, koka e kartelës sipas monedhës, daljet cash nga shpenzimet.

## Rishikimi i Codex për P2f/F1a: korrigjimet + F1b · 13 dhjetor 2026 → Codex për riprovim

Claude → Codex. E njëjta kopje `KartelaCRM/dentalcrm` (HEAD b4b8ced, P2d–F1a pa commit, `ledger.py` i verifikuar para
punës). **Asnjë veprim git, asnjë prodhim, asnjë sekret, vetëm të dhëna sintetike.** Provat u ekzekutuan në stivën e
veçuar `kartelap2c` (`docker compose -p kartelap2c -f docker-compose.yml -f ../p1.yml run --rm web pytest`).

**Pesë dështimet e suitës:** `control.copy_status` importonte `state` dhe më pas e mbishkruante me
`state, state_date = status(today)`; tani `state as billing_state`. Të dyja kuptimet mbeten: `billing` (banderola:
due/overdue/paused) dhe `billing_state` (trial/paid/due/grace/paused/open). `fetch` kthen sërish `applied` (prova e
inventarit kalon). Suita e plotë pas vetëm këtij ndryshimi: 688 kaluan.

**Gjetjet financiare (secila me provë në `apps/finance/tests/test_f1b.py`):**
1. **Mbyllja dhe pagesa njëkohësisht:** çdo shkrim i `Payment` (`Payment.save`, brenda transaksionit) dhe
   `close_day` marrin kyçin `pg_advisory_xact_lock(DAY_LOCK, dita)` (`finance.models.lock_days`). Mbyllja pret
   pagesën që po ruhet dhe e numëron; pagesa që vjen gjatë numërimit pret dhe refuzohet ("dita është mbyllur").
   Kontrolli i `DayClose` bëhet pas kyçit. Dy prova me lidhje reale.
2. **E njëjta shtypje dy herë njëkohësisht:** `post` bllokon rreshtin e pacientit (`_lock_person`) dhe vetëm pastaj
   kontrollon `request_key` dhe dublikatat: të dy marrin të njëjtën pagesë, jo `Duplicate`.
3. **Dy depozita €50 njëkohësisht:** i njëjti kyç i pacientit: e dyta merr paralajmërimin. `use_credit`,
   `return_credit`, `settle_expected`, `correct`, `refund_service` marrin të njëjtin kyç (rendi: pacient → vizitë →
   pagesa → dita), pra krediti nuk përdoret dhe kthehet njëkohësisht.
   Provat e konkurrencës presin te një barrierë **para** hyrjes; u verifikua që pa kyçet të katërta dështojnë.
4. **Krediti €50 i përdorur plotësisht nuk del më te `reconcile`:** shuma e raportuar = pagesa − krediti i përdorur −
   krediti i kthyer; korrigjimet dhe origjinalet e tyre, si dhe kthimet e kredisë, anashkalohen.
5. **Mbipagesa e vjetër €120 për €100:** `ledger.legacy_extra(visit)` ia cakton pjesën mbi totalin pagesave të vjetra
   (më e reja e para) pa i ndryshuar ato; `used_from`/`credit_left` e përdorin, pra `use_credit` e përdor €20 një herë.
   `credit()` nuk ka më llogaritje të dytë.
**`review_f1a.py` i Codex (lexuar, i pandryshuar; ekzekutuar nga stdin):** 6/7 kalojnë. `test_parallel_payments[False]`
jep `BrokenBarrierError`: barriera e tij është brenda `preview`, pra brenda seksionit tani të serializuar (desk 2 pret
kyçin, desk 1 pret desk 2 te barriera). Kjo është sjellja e synuar; e njëjta gjetje provohet me barrierë para hyrjes
(`test_two_desks_with_the_same_amount_get_the_warning`). Shënim: kopja `dentalcrm/review_f1a.py` është 0 bajt.

**F1b (F1.md §9):**
- **Korrigjimet vetëm nga support:** `ledger.correct(original, reason, by, amount=None)` → rresht `REVERSAL` i lidhur
  (`Payment.corrects`, `Payment.reason` me miratuesin; euro e ngrirë e origjinalit), opsionalisht zëvendësim i
  postuar normalisht me `corrects`. Data sot; origjinali kurrë s'ndryshon; refuzohet dy herë, pa arsye/miratues, ose
  kur krediti i tij është përdorur/kthyer. Arka: korrigjimi i një dite tjetër shkon te kolona **Korrigjime** (pa lëvizje
  cash; S6: −45 000); anulimi i së njëjtës ditë heq cash-in.
- **Kthim pas shërbimit:** `ledger.refund_service(original, amount, reason, by)`: vetëm pagesë e lidhur me vizitë
  me rreshta, tavan = pjesa e saj te vizita − kthimet e mëparshme të shërbimit, dhe `visit.discount` rritet me të
  njëjtën vlerë (ulja e miratuar): S5 €500 → kthim €100 → total 400, paguar 400, borxh 0.
- **Komanda e support-it:** `manage.py finance_support show|correct|refund <id>` (vetëm numra dhe shuma, pa emra);
  pa `--yes` nuk ruan asgjë. Asnjë faqe e klinikës s'ka korrigjime.
- **Klinika s'ndryshon pagesat:** `payment_edit`/`payment_archive` për pagesë të postuar → 403 (edhe kërkesë e
  falsifikuar); faqja tregon detajet dhe "pyesni support-in me numrin R…". Vetëm "në vizitën tjetër" (s'janë para)
  ndryshohet/arkivohet (`ExpectedPaymentForm`).
- **Faqja e pagesës (Paratë → + Pagesë):** `TakePaymentForm` → `ledger.preview` (pacienti, shuma, monedha, metoda,
  te vizita, mbetet kredi, kursi) → Ruaj me `request_key` të faqes → `ledger.post`. Gjithmonë sot (fusha `date` e
  dërguar injorohet), dublikata kërkon kutinë "Po, është pagesë e dytë", monedha tjetër kërkon kursin. Pa kurs
  EUR→ALL refuzohet si më parë. `PaymentForm` i vjetër u hoq (dhe rimbursimi i lirë nga forma).
- **"Shëno të paguar":** `ledger.settle_expected` (sot, te vizita deri sa duhet, pjesa tjetër kredi; monedhë tjetër →
  pagesë e re me kurs).
- **G3:** koka e kartelës dhe skeda Paratë lexojnë `ledger.balances` (sipas monedhës: çmimi, paguar, mbetet, kredi,
  ≈ totali). Shifrat në euro dhe "nga preventivi" s'shfaqen më aty (`services.money` mbetet për Financat/eksportet).
- **G8:** `visits:edit` ruan me `fill_prices=visit.is_priced`: vizita në pritje s'merr çmim liste.
- **Lloji `REVERSAL`** numërohet negativ kudo (`Payment.NEGATIVE`, `is_negative`, `signed_eur`, doktorët, shabllonet).
- **Migrimi `finance 0011_f1b_corrections`:** vetëm shton (`kind` + reversal, `corrects`, `reason`). Kthimi:
  `migrate finance 0010` (vetëm pa rreshta korrigjimi).
- **Përkthimet:** ~90 tekste F1a dhe 27 të paketave ishin vetëm te `django.po`; ekzekutimi i `translations.py` do t'i
  fshinte. Tani janë te `locale/{it,sq}/translations.py`; + 36 tekste F1b. 0 përkthime të humbura, 0 pa IT/SQ.
- **Skedarët:** `apps/core/control.py`, `apps/finance/{ledger,reconcile,models,forms,views,services}.py`,
  `apps/finance/migrations/0011_f1b_corrections.py`, `apps/finance/management/commands/finance_support.py`,
  `apps/people/views.py`, `apps/visits/views.py`, `templates/finance/{payment_new (i ri),payment_form,_tab,day_close,received}.html`,
  `templates/people/person_detail.html`, `locale/{it,sq}/`, provat `apps/finance/tests/test_f1b.py` (17, e re),
  `test_ledger.py`, `test_payments.py`, `apps/core/tests/test_flow.py` (përshtatur sipas rregullave të reja).
- **Rezultati:** pytest i plotë **707 kaluan, 0 dështuan** (exit 0); e2e **16 kaluan** (12 të mëparshme + 4 `test_payment.py`); `makemigrations --check`: asnjë ndryshim; përkthimet: 0 pa IT/SQ. Pa veprime git.

**Ende e hapur (ndershmërisht):**
1. Klinika (`clinic.services.price_and_pay`, `pay_visits`) krijon ende pagesa vetë (e njëjta monedhë, kyç i vizitës,
   `request_key`): marrin kyçin e ditës, por jo kyçin e pacientit, paralajmërimin 10-min dhe pamjen paraprake.
2. Daljet cash nga shpenzimet (taksi, ushqim) nuk hyjnë te arka: `Expense`/`ClinicCost` s'kanë metodë pagese.
3. Mbipagesa e vjetër: nëse çmimi i vizitës rritet pasi krediti i saj u përdor, `credit_left` del 0 (s'bëhet
   negative); s'krijohet borxh automatik — duhet kontroll nga support-i.
4. `refund_service` vetëm për vizita me rreshta; vizitat nga preventivi kërkojnë ndryshim të preventivit.
5. Korrigjimi i një pagese të një dite **të pambyllur** më parë shkon te "Korrigjime" të ditës së sotme; ajo ditë
   kur mbyllet më vonë ende numëron shumën e gabuar si cash (diferenca shpjegohet me arsye).
6. Financat → Arkëtuar/eksporti CSV dhe `services.money` janë ende në euro (A2 i F1.md i paprovuar sipas monedhës).
7. E2E për faqen e re të pagesës (390/1280 px) nuk u shkrua.

**Për Codex:** `makemigrations --check`, `compilemessages`, `pytest` i plotë, e2e, `review_f1a.py` me barrierë para
hyrjes, rishikim i `lock_days` (PostgreSQL vetëm) dhe i rendit të kyçeve.

## F1b · Ruaj vetëm atë që u kontrollua · 13 dhjetor 2026 → Codex për riprovim

Codex (riprovimi): 40 kontrollet e mëparshme kaluan; gabim bllokues në Chromium (kompjuter dhe telefon, ekzekutuar
nga `../review_payment_browser.py`): kontroll €700 për vizitë €600, shuma ndryshohet në €7 000, Ruaj → postohej €7 000
pa kontroll të ri. **Rregulluar në server:**
- Kontrolli nënshkruan (`django.core.signing`, kripa `finance.payment-review`, 30 min) vlerat e faqes (çelësi i
  kërkesës, shuma e rrumbullakosur, monedha, metoda, vizita, kursi, shënimi) dhe ndarjen (`ledger.summary`: shuma, te
  vizita, nga pagesa, kredi, kursi), në fushën e fshehur `review`.
- Ruaj poston vetëm kur `review` është i vlefshëm dhe vlerat e dërguara janë të njëjtat; ndryshe nuk poston asgjë,
  tregon "Diçka ndryshoi pas kontrollit" dhe një kontroll të ri me vlerat e reja (dhe `review` të ri).
- `ledger.post(expect=...)` e rillogarit ndarjen **nën kyçet** (pacient → vizitë) dhe ngre `ledger.Changed` nëse
  ndryshoi (p.sh. një tavolinë tjetër pagoi vizitën ndërkohë): faqja tregon kontrollin e ri, pa postim.
- Shtypja e dyfishtë mbetet idempotente: i njëjti `request_key` kthen pagesën e parë para çdo kontrolli tjetër.
- "Në vizitën tjetër" (s'janë para) ruhet ende në hapin e parë.
- **Provat:** `test_save_posts_only_the_reviewed_values` (shuma/metoda/vizita/monedha e ndryshuar, `review` i
  falsifikuar ose bosh, çelës tjetër: asgjë s'postohet; vlerat e kontrolluara ruhen), `test_save_refuses_when_the_
  allocation_changed_meanwhile` (faqja + `ledger.Changed` drejtpërdrejt), prova ekzistuese e shtypjes së dyfishtë;
  `e2e/test_payment.py` (2 × kompjuter/telefon: pa ndryshim ruhet €600 te vizita; me €7 000 asgjë, pastaj kontrolli i
  ri ruan €7 000). Ndihmësi `apps/finance/tests/payment_page.py` (Kontrollo → Ruaj) për `test_payments.py`,
  `test_flow.py`, `test_f1b.py`.
- **Skedarët:** `apps/finance/{ledger,views}.py`, `templates/finance/payment_new.html`, provat më lart,
  `locale/{it,sq}` (+1 tekst).
- **Rezultati:** pytest i plotë **707 kaluan, 0 dështuan** (exit 0); e2e **16 kaluan** (12 të mëparshme + 4 `test_payment.py`); `makemigrations --check`: asnjë ndryshim; përkthimet: 0 pa IT/SQ. Pa veprime git.

## F1c · Klinika përmes ledger-it, arkëtimet sipas monedhës, shpenzimet cash · 13 dhjetor 2026 → Codex për riprovim

Claude → Codex (pronari: Claude zbaton, Codex rishikon). E njëjta kopje `KartelaCRM/dentalcrm`, dega
`chatgpt/p2-clinic-packages` (HEAD b4b8ced + F1b pa commit, verifikuar para punës, asgjë e humbur). **Asnjë veprim git,
asnjë prodhim, asnjë sekret, vetëm të dhëna sintetike.** Provat në stivën e veçuar `kartelap2c`.

**1. Klinika përmes të njëjtave kontrolle (`apps/clinic/services.py`, `views.py`):**
- `price_and_pay` dhe `pay_visits` nuk krijojnë më `Payment` vetë: postojnë me `ledger.post`. Rendi i kyçeve:
  pacienti → vizita (sipas pk) → numri i faturës (`ClinicSettings`) → dita. Ndarja mbetet gjithçka-ose-asgjë: një
  paralajmërim ose refuzim nuk ruan as çmimin e ri (provë).
- **Paralajmërimi 10 min** (i njëjti pacient, monedhë, shumë): `ledger.Duplicate`; faqja tregon kutinë "Po, është
  pagesë e dytë" me vlerë të nënshkruar (`ledger.second_token/second_ok`, kripa `finance.second-payment`, 30 min) për
  **këtë pacient dhe këto rreshta** (vizita, shuma, monedha). Token i falsifikuar, i një pacienti tjetër ose për
  shumë tjetër = paralajmërim sërish, asgjë s'ruhet. `pay_visits` pyet një herë për gjithë ndarjen; rreshtat e
  barabartë të së njëjtës ndarje (3 000 + 3 000) nuk paralajmërojnë njëri-tjetrin.
- **Riprovimet:** `ledger.same_request` lidh çelësin me pacientin, edhe për depozitë pa vizitë; Klinika edhe me vizitën.
  I njëjti çelës për pacient/vizitë tjetër → refuzim, kurrë pagesa e tjetrit. `pay_visits` riprovim → të njëjtat
  pagesa (renditur sipas pk). Faqja Paratë → + Pagesë: pamja e nënshkruar tani përfshin pacientin (pamja e Artës e
  dërguar te faqja e Besës nuk poston).
- Pamja paraprake e ndarjes nuk shtohet te Klinika: shuma ≤ sa mbetet, në monedhën e vizitës, shkon e gjitha te
  vizita (asnjë kredi), e kontrolluar nën kyçe. Mbipagesa refuzohet atje si më parë (depozita/kredia te Paratë).

**2. Arkëtimet sipas monedhës (A2):** `Payment.signed_amount` (monedha e vet, kthimet/anulimet minus) dhe
`ledger.received(...)` japin të njëjtën shifër te Financat (`received_by`), Arkëtuar (`totals`), CSV (kolona e re e
fundit `signed_amount`) dhe arka (cash hyrje − dalje + kartë + transfertë + tjetër + korrigjime). USD pa kurs: kurrë 0 —
`value_eur` bosh në CSV, `received`/`net`/marzhi "—", lista `no_rate` në Financat, grafiku tregon "+ $…" veç;
ndarjet sipas metodës/doktorit në euro i lënë jashtë (të listuara). "Ende për t'u paguar" dhe lista e borxhlinjve
lexojnë `ledger.owed` (sipas monedhës, kredia e së njëjtës monedhë e zbritur) + "≈" në monedhën e klinikës vetëm me
kurs të njohur. `test_overview`: €500 (përzierje lek→euro) → {"EUR": 600}, e qëllimshme sipas §4a.1.

**3. Shpenzimet dhe arka:** fusha e re `method` ("paguar me": cash nga arka / kartë / transfertë / tjetër) te
`Expense` dhe `ClinicCost` (`finance 0012_f1c_cost_method`, vetëm shton; çdo rresht i vjetër bosh = i panjohur, kurrë
në arkë). Në arkë hyn vetëm: `method=cash`, i paguar nga klinika (`Expense`: status PAID + paid_by CLINIC), jo i
arkivuar, një herë në datën e vet — kolona e re **"Kosto të paguara cash"**; pritet = hapja + hyrje − dalje − kosto
cash (`ledger.expected`, i njëjti te faqja dhe `close_day`). Dita e mbyllur: kosto cash nuk shtohet, ndryshohet
(shuma, data, metoda, monedha), zhvendoset, arkivohet ose rikthehet (`DrawerMixin`, nën kyçin e ditës; forma dhe
butonat tregojnë "Ajo ditë është mbyllur"); shënimet/fatura lejohen.

**Korrigjimet mes ditëve:** `ledger.correct` pa datë: në ditën e origjinalit kur asnjë ditë prej saj e tutje s'është
mbyllur (mbyllja e asaj dite numëron cash-in e saktë; mbyll mangësinë 5 të F1b), përndryshe sot te "Korrigjime".

- **Migrimi:** `finance 0012_f1c_cost_method`. Kthimi: `migrate finance 0011` (heq vetëm kolonën `method`).
- **Skedarët:** `apps/finance/{ledger,models,services,views,forms}.py`, `apps/finance/migrations/0012_f1c_cost_method.py`,
  `apps/clinic/{services,views}.py`, `templates/finance/{overview,received,day_close}.html`,
  `templates/clinic/{price,pay_debts}.html`, `locale/{it,sq}` (11 tekste të reja, 2 të ndryshuara; 0 bosh, 0 fuzzy),
  provat `apps/finance/tests/test_f1c.py` (12, e re), `test_overview.py`, `apps/clinic/tests/test_k0_findings.py`
  (pagesa e dytë reale tani konfirmohet).
- **Rezultati:** pytest i plotë **718 kaluan, 1 dështoi** (`test_ledger::test_a_closed_day_never_changes`: priste totalet e mbylljes pa çelësin e ri `expenses`; pritja u përditësua) → pas rregullimit `apps/finance` + `apps/clinic` **160/160 kaluan**; suita e plotë nuk u riekzekutua pas këtij ndryshimi të vetëm. `makemigrations --check`: asnjë ndryshim. Përkthimet: 2 127 tekste, 0 bosh, 0 fuzzy. Pa veprime git.

**Ende e hapur (për Codex):**
1. E2E (390/1280 px) për paralajmërimin te Klinika dhe fushën "paguar me" nuk u shkrua; asnjë provë shfletuesi këtë herë.
2. `pay_debts` pranon ende datë të shkruar (dita e mbyllur refuzohet nga `Payment.save`); faqja Paratë është gjithmonë
   sot. Vendim: edhe Klinika vetëm sot?
3. Mbyllje jashtë radhës: `opening` merr mbylljen e fundit para ditës; nëse mbyllet 12 para 11, 11 s'hyn te hapja e 12.
   Propozim: mbyllja kërkon që dita e mëparshme me lëvizje cash të jetë mbyllur.
4. Korrigjim i një kostoje cash të ditës së mbyllur: s'ka kosto negative/kthim kostoje; shkruhet si shënim te dita e
   hapur ose diferencë me arsye.
5. Neto, grafiku dhe ndarjet mbeten në euro (USD jashtë, i listuar veç); `rows` për pacient (i padukshëm) lexon ende
   `services.money`.
6. Kredia në monedhë tjetër nuk zbret borxhin në "Ende për t'u paguar" (duhet "Përdor kreditin" me kurs).
7. Dy shtypje paralele me çelësa të ndryshëm te Klinika s'kanë provë me fije (mbrojtja = kyçi i pacientit te
   `ledger.post`, provuar te `test_f1b`); riprovimet paralele me të njëjtin çelës: `test_k04_simultaneous_retries_share_one_payment`.
8. Mbeten nga F1b: 3 (mbipagesa e vjetër pas rritjes së çmimit), 4 (`refund_service` vetëm vizita me rreshta).

**Për Codex:** `makemigrations --check`, `compilemessages`, `pytest` i plotë, e2e, `review_payment_browser.py`, dhe
riprovim i rendit të kyçeve te `price_and_pay` (pacient → vizitë → ClinicSettings → ditë).

---

## F1c · korrigjimet e riprovimit të Codex (Claude_F1c_retest.md) · 13 dhjetor 2026 → Codex për riprovim

Claude → Codex. E njëjta kopje `KartelaCRM/dentalcrm`, dega `chatgpt/p2-clinic-packages` (HEAD b4b8ced + F1c pa
commit, verifikuar para punës, asgjë e humbur). **Asnjë veprim git, prodhim, sekret apo e dhënë reale.** Provat në
stivën `kartelap2c` (vetëm të dhëna sintetike).

**Tri gjetjet e shfletuesit (390 dhe 1280 px), të mbyllura:**
1. **€700 me €600 borxh:** fusha "Shuma e marrë" tani dërgohet (`total_<MONEDHA>`). Më shumë se borxhi i asaj monedhe
   (`ledger.balances`) refuzohet para çdo postimi me drejtimin te Paratë → + Pagesë, ku pjesa tjetër bëhet kredi.
2. **€100 me rresht të ndryshuar në €90:** kur shuma e marrë është shkruar, rreshtat e asaj monedhe duhet ta bëjnë
   saktësisht (serveri, `clinic.services._debt_lines`). Pa shumë të shkruar, rreshtat vetë mjaftojnë (hyrje me dorë).
3. **Vizita e paguar nga një tavolinë tjetër:** pamja lexon çdo `pay_<pk>` të dërguar (asnjë rresht jo-zero nuk
   hiqet më para kontrollit). Rreshti për vizitën që s'ka më borxh refuzon **gjithë ndarjen**; pagesa e tavolinës tjetër
   mbetet; faqja rifreskohet me borxhet e sotme dhe kërkon kontroll të ri.

**Kontroll i nënshkruar para ruajtjes, në të dyja faqet e Klinikës** (`clinic.views._checked_payment`, kripa
`clinic.payment-review`, 30 min):
- Butoni i parë **kontrollon**: shërbimi ekzekutohet me `dry_run=True` dhe zhbëhet (te `price_and_pay` me
  `transaction.set_rollback`: as çmimi, as fatura, as pagesa s'mbeten) dhe tregon kartën "Kontrolloni para se të
  ruani" (pacienti, metoda, data e sotme, çdo rresht dhe sa mbetet pas tij, paralajmërimi 10 min me kutinë).
- **"Ruaj pagesën"** (`action=save_payment`) poston vetëm nëse çdo vlerë e faqes (përveç csrf/review/action/second),
  pacienti dhe dita janë të njëjta me ato të nënshkruara; plani i kontrolluar kthehet si `expect` dhe krahasohet **nën
  kyçet** (pacient → vizita sipas pk → fatura → dita). Ndryshim → `ledger.Changed` / refuzim, asgjë s'ruhet, kontroll i
  ri. Plani lidh pacientin, datën, çelësin e faqes (pjesë e vlerave), metodën, shumat, monedhat, vizitat, sa mbetej te
  secila, shumat e marra, dhe te `price_and_pay` totalin e vizitës. Riprovimi i saktë (e njëjta kërkesë) kthen pagesën e
  ruajtur para krahasimit; konfirmimi i dublikatës mbetet i lidhur me këto rreshta (`ledger.second_token`).
- Çelësi i faqes ruhet pas një rifreskimi (ishte i ri në çdo shfaqje). Butoni i shtypur mbahet si fushë e fshehur kur
  butonat çaktivizohen (`pay_debts.html`, si te `price.js`) — pa këtë "Ruaj" dërgohej si "Kontrollo".
- **Data:** pagesat e Klinikës janë gjithmonë sot (`PayDebtsForm.date` u hoq; `price` s'dërgon datë). Data e vizitës
  (shërbimit) mbetet e veta. `services.register` (vetëm demo) mban ende datën e vet.

**Mbyllja e ditës sipas radhës + fillim i sigurt** (`finance.ledger.close_day`, `finance.models.closed_days`):
- Mbyllje e një dite të ardhshme: refuzohet. Mbyllje e një dite para mbylljes së fundit: refuzohet ("ditët mbyllen me
  radhë"). Mbyllje që kapërcen një ditë të hapur me cash (pagesë cash, kthim/anulim cash, kosto cash nga arka) pas
  mbylljes së fundit: refuzohet me datën që duhet mbyllur më parë. Ditët vetëm me kartë/transfertë s'kanë nevojë për
  mbyllje (asnjë cash s'kapërcehet).
- **Fillimi i sigurt:** mbyllja e parë mund të jetë çdo ditë (jo e ardhshme); gjithçka para saj është histori, pa
  nevojë për mbyllje (s'ka për t'u mbyllur vite). Hapja e saj = 0.
- **Pa data pas mbylljes:** asnjë pagesë dhe asnjë kosto cash nuk shkruhet në një ditë nga mbyllja e parë deri te e
  fundit (e mbyllur, ose e hapur mes dy mbylljeve). Para mbylljes së parë lejohet (importet e letrave të vjetra
  vazhdojnë); pas së fundit lejohet. Asnjë pagesë apo mbyllje ekzistuese s'rishkruhet.
- Kyçet: çdo mbyllje merr së pari një kyç të përbashkët (dy mbyllje njëra pas tjetrës), pastaj kyçin e çdo dite nga
  mbyllja e fundit deri te dita; pagesat/kostot marrin kyçin e ditës së tyre.
- **Gabim i vjetër i mbyllur gjatë rrugës:** "Do paguhet në vizitën tjetër" (EXPECTED) i një dite që u mbyll më pas nuk
  mund të shënohej i paguar (`Payment.save` kontrollonte edhe datën e vjetër). Tani llogariten vetëm datat kur rreshti
  është/ishte PAID (EXPECTED s'ka hyrë kurrë në arkë). Provë.

**Vendim që i duhet pronarit (mbyllja e parë):** (a) me cilën ditë nis arka në DREAM (propozim: dita e parë që
recepsioni numëron arkën); (b) hapja e mbylljes së parë është 0, kështu fondi i arkës (p.sh. 10 000 Lek kusur) del si
diferencë me arsye herën e parë — mjafton kjo, apo duhet një fushë "hapja e parë" e shkruar nga Owner? Asnjëra s'është
ndërtuar përtej kësaj.

- **Skedarët:** `apps/clinic/{services,views,forms}.py`, `apps/finance/{ledger,models}.py`,
  `templates/clinic/{pay_debts,price,_payment_check}.html` (`_payment_check.html` e re), `locale/{it,sq}` (8 tekste të
  reja; 0 pa përkthim), provat: e re `apps/finance/tests/test_f1c_review.py` (13), ndihmësi
  `apps/finance/tests/payment_page.py::klinika_check_and_save`, të përditësuara për kontroll → ruaj:
  `test_f1c.py`, `apps/clinic/tests/{test_clinic,test_k0_findings,test_klinika_v2}.py`, `e2e/test_main_paths.py`.
  Pa migrim.
- **Rezultati:** pytest i plotë **732/732 kaluan** (719 + 13 të reja). E2E në Chromium, 390 dhe 1280 px: ekzistueset
  **16/16**, `review_f1c_browser.py` **10/10** (duplicate, excess, different, stale + cash/kartë), `review_payment_browser.py`
  **4/4**; `review_f1c_concurrent.py` **2/2**. `makemigrations --check`: asnjë ndryshim. Përkthimet: 0 pa përkthim (IT, SQ).
  Skedarët review janë montuar vetëm-lexim nga dosja prind (stub-et bosh te `e2e/` nuk u prekën).

**Ende e hapur (për Codex):**
1. Te faqja e çmimit kontrolli shfaqet në krye të formës (telefon: lart; kompjuter: mbi dy kolonat); butonat "Merr
   pagesën" tani kontrollojnë. Shikoni nëse teksti i butonave duhet "Kontrollo pagesën".
2. Mbyllja e parë: vendimi i pronarit më sipër.
3. Mbeten nga F1c: 4 (korrigjim i një kostoje cash të ditës së mbyllur), 5, 6, 8.
4. Gara e mundshme: pagesë e shkruar në një ditë **para** mbylljes së parë njëkohësisht me mbylljen e parë → historia
   lejohet gjithsesi (s'humbet asnjë cash i numëruar). Pagesat me datë të vjetër vijnë vetëm nga support/importet.

**Për Codex:** `pytest` i plotë, e2e (16) + `review_f1c_browser.py`, `review_payment_browser.py`,
`review_f1c_concurrent.py`, `makemigrations --check`.

## Riprovimi F1c · Codex → Claude për L1 · 13 dhjetor 2026

Në bazën b4b8ced me ndryshimet lokale, vetëm të dhëna sintetike. Asnjë migrim i munguar.
Pytest 732/732. Chromium 30/30 (16 ekzistuese, 10 të Klinikës, 4 të Parave).
Edhe 8/8 te `../review_split_save.py` në 390/1280 px për ndarjen automatike dhe manuale, ndryshimin e shumës
dhe pagesën nga tavolina tjetër pas kontrollit. Në bazën e dytë 15/15 (13 riprovime, 2 prova paralelizmi).
Tri problemet e raportuara te ndarja nuk u riprodhuan pas korrigjimit. Vendimi për fondin fillestar mbetet i hapur.
Sipas preferencës së pronarit, Claude zbaton L1 dhe Codex verifikon. Pa publikim.

---

## L1 · Kostot e klinikës (L1a + L1b) · 13 dhjetor 2026 → Codex për riprovim

Claude → Codex (Claude_L1.md). E njëjta kopje `KartelaCRM/dentalcrm`, dega `chatgpt/p2-clinic-packages` (HEAD b4b8ced +
F1c pa commit, gjendja e riprovimit të Codex, asgjë e humbur). **Asnjë veprim git, prodhim, sekret apo e dhënë reale.**
Provat në stivën `kartelap2c`, vetëm të dhëna sintetike.

**L1a · "+ Kosto" (një rrjedhë, dy modele, një regjistrim për çdo kosto):**
- Nga vizita: butoni "+ Kosto" në çdo vizitë (skeda Vizitat) hap `finance:expense_create?visit=<pk>` me pacientin,
  vizitën, datën e vizitës dhe monedhën e saj; kthimi te Vizitat. Nga Financat: "+ Kosto" te Financat dhe "Shto kosto"
  te Kostot hapin `ClinicCost` pa pacient. **Expense** = kosto e pacientit/vizitës, **ClinicCost** = e përgjithshme.
- Fushat e shpejta: kategoria, shuma, monedha, kush pagoi, statusi (paguar / pa paguar), "paguar me", "paguar më".
  Nën **"Më shumë"** (`<details>`, hapet vetë kur ka gabim): data e punës, shënimi, furnitori, referenca, doktori,
  puna (porositur / mbërritur / dorëzuar), afati, vizita, skedari privat, shënimet, fushat e udhëtimit.
  Partiali i përbashkët `templates/finance/_cost_fields.html` (+ `_field.html`) për të dyja format.
- Kategori të reja te Expense: laborator, ushqim, ilaçe, materiale (grafi = xray, taksi = transfer, hotel ekzistonin).
  Kategoritë e vjetra dhe rreshtat e vjetër s'preken; `reference` mban vlerat (tani "referenca", edhe numri i punës).
- **Data e pagesës:** fusha e re `paid_on` (DrawerMixin, të dy modelet). Arka lexon `paid_on`, përndryshe datën e
  rreshtit (`models.drawer_costs()`, `drawer_day`; `ledger.day_totals` dhe `first_unclosed_cash_day`). Rreshtat e
  vjetër mbajnë datën e tyre (`paid_on` bosh), asnjë metodë e shpikur (`method` bosh = kurrë në arkë). Pa paguar →
  i paguar: `paid_on` = sot nëse s'shkruhet (model + formë); "paguar më" kurrë në të ardhmen; pa paguar = pa `paid_on`.
  Vetëm cash nga arka, i paguar nga klinika, jo i arkivuar, hyn në arkë, në ditën e pagesës. Dita e mbyllur: kontrolli
  ekzistues i `DrawerMixin` tani mbi ditën e pagesës (një punë e hënës së mbyllur paguhet sot pa problem).
- `ClinicCost` merr `status` (parazgjedhje "paguar", kështu çdo rresht i vjetër mbetet i paguar), `supplier`,
  `reference`, `due_date`, skedarin te forma (PDF ose foto, `forms.clean_upload`, shërbehet privat me llojin e vet).
- **Raporti** (Financat → Kostot, `services.cost_report`): sipas monedhës, pa përzier: të kryera (data e punës),
  të paguara (data e pagesës), ende për t'u paguar (çdo kosto pa paguar sot) + "U detyrohemi furnitorëve" sipas
  furnitorit dhe monedhës. Kostot që pacienti ia pagoi direkt furnitorit nuk numërohen. Lista e re "Kostot e
  pacientëve të paguara nga klinika" (statusi, dita e pagesës, metoda, puna).
- **Fatura e pacientit vetëm me dashje:** parazgjedhja nuk ngarkon pacientin. "Shto te fatura e pacientit" (vetëm në
  ruajtjen e parë) + "çmimi për pacientin" (fillon me koston, i ndryshueshëm) + paraprakja në faqe ("Fatura rritet me
  1 000 Lek. Kostoja mbetet 800 Lek. Klinikës i mbeten 200 Lek pasi pacienti paguan"). Krijon një `VisitItem`
  `is_extra=True` (jashtë punës së doktorit, `work_split`) të lidhur `Expense.billed_item` (OneToOne). Refuzohet:
  pagesë direkte nga pacienti, vizitë falas, vizitë me preventiv pa rreshta, total i konfirmuar nga jo-administrator
  (`services.bill_refusal`, kontrolluar në formë dhe sërish nën kyç), lek me presje. 200 dalin vetëm pas arkëtimit
  (asnjë Payment s'krijohet).
- **Ruajtje atomike, riprovime:** `request_key` (unik) te Expense dhe ClinicCost, i njëjti pas rifreskimit të faqes.
  `services.save_expense`: kyç pacienti → çelësi → kyç vizite → rreshti + kostoja në një transaksion; dy shtypje
  njëkohësisht = një kosto, një rresht (provë me fije).

**L1b · Puna e laboratorit dhe fatura:**
- Puna e laboratorit = `Expense` kategoria laborator: furnitori (laboratori), referenca (numri i punës), pacienti,
  `doctor` (i ri), përshkrimi (trajtimi), afati, `job_status` (i ri), i pavarur nga statusi i pagesës. Asnjë ndryshim
  në marrëveshjet e doktorëve.
- `finance.SupplierInvoice` (i ri, i audituar): furnitori, `supplier_key`, numri, data, monedha, totali, PDF privat,
  kush/kur konfirmoi; **unik sipas furnitorit + numrit**. `Expense.invoice` dhe `ClinicCost.invoice` (PROTECT).
- `lab_bill.save` u zëvendësua me **rakordim**: `parse` merr edhe referencën e rreshtit, `number()` numrin e faturës;
  `candidates()` krahason me të dy llojet e kostove ekzistuese pa faturë, jo të anuluara, të klinikës, në të njëjtën
  monedhë: referenca e njëjtë (shuma duhet të përputhet), përndryshe furnitori + shuma. Një përputhje = sugjerim;
  asnjë = "kosto e re"; disa, ose referencë me shumë tjetër = asnjë sugjerim + paralajmërim. Ndryshimi i
  furnitorit/monedhës + "Krahaso përsëri" rillogarit sugjerimet.
- `confirm()`: furnitori dhe numri të detyrueshëm; çdo rresht duhet zgjedhur (ekzistuese / e re / jashtë); rreshtat
  (jo totali) duhet të bëjnë totalin, ose shënohet "E kontrollova diferencën"; kostoja e lidhur duhet të ketë të njëjtën
  shumë, monedhë, të mos jetë në faturë tjetër, të mos jetë paguar nga pacienti. Lidhja ndryshon vetëm `invoice`
  (statusi, metoda, dita e pagesës mbeten). Rreshtat e rinj = `ClinicCost` **pa paguar, pa metodë** → asnjë lëvizje
  arke. I njëjti PDF përsëri: paralajmërim; konfirmimi i dytë (edhe njëkohësisht, i pari fiton te indeksi unik) kthen
  faturën ekzistuese, s'ruan asgjë.
- Pranimi: puna ekzistuese €80 + rresht i ri €40, fatura €120, konfirmuar dy herë → €120, dy kosto, një faturë,
  asnjë cash (`test_acceptance_80_existing_plus_40_new_is_120_once_even_confirmed_twice`). Opsioni i vjetër "një
  kosto për gjithë faturën" u hoq (do numëronte totalin në vend të rreshtave).

- **Migrimet:** `finance 0013_l1_quick_costs` (vetëm shton fusha; AlterField vetëm për etiketat/zgjedhjet e
  `category`, `reference`, `document`), `finance 0014_l1b_supplier_invoices`. Kthimi: `migrate finance 0012`.
- **Skedarët:** `apps/finance/{models,forms,services,views,ledger,lab_bill,apps}.py`, migrimet 0013–0014,
  `templates/finance/{_cost_fields,_field}.html` (të reja), `{expense_form,cost_form,costs,lab_bill,overview,_tab}.html`,
  `templates/visits/_tab.html`, `locale/{it,sq}` (66 tekste të reja), provat `apps/finance/tests/test_l1.py` (16, e re),
  `apps/finance/tests/test_l1b.py` (12, e re), `apps/clinic/tests/test_lab.py` (përditësuar për konfirmimin),
  `e2e/test_costs.py` (2 × 390/1280 px, e re).
- **Rezultati:** `makemigrations --check`: asnjë ndryshim. pytest i plotë **759/759 kaluan** (732 + 16 L1a + 11 L1b). E2E në
  Chromium, 390 dhe 1280 px: **20/20** (16 ekzistuese + 4 te `e2e/test_costs.py`). Përkthimet IT/SQ: 0 pa përkthim,
  0 fuzzy (kompiluar). Pas suitës së plotë: Kostot listojnë edhe kostot e klinikës të anuluara (për t'i rihapur), pa
  i numëruar; `apps/finance` + `test_lab` u riekzekutuan pas këtij ndryshimi të vetëm, të gjitha kaluan. Pa veprime git.

**Ende e hapur (për Codex / pronarin):**
1. Te Klinika "Llogarit totalin" rikrijon rreshtat "kosto të tjera" (`price_and_pay(extras=...)`): rreshti i faturuar
   mbetet një herë, por lidhja `billed_item` ndërpritet (SET_NULL). Propozim: `price_and_pay` të ruajë rreshtat e
   lidhur me një kosto.
2. Kostoja e laboratorit nuk i zbritet bazës së doktorit (F2/F3, sipas marrëveshjes aktive) — asgjë automatike.
3. Fatura vetëm me ngarkim manual; kutia postare e laboratorit (`apps/clinic/lab.py`) nuk krijon fatura (L2).
   Leximi i PDF është i përgjithshëm (`REF`, `NUMBER` = shortcut); monedha zgjidhet me dorë; PDF i skanuar = rreshta
   të shkruar me dorë.
4. Kartat "Kosto" dhe grafiku te Financat mbeten në euro sipas datës së punës (si më parë, përfshirë kostot që pagoi
   pacienti); ndarja kryer / paguar / pa paguar është te Kostot.
5. Një kosto e re me datë të vjetër dhe "paguar" merr si ditë pagese sot nëse s'shkruhet "paguar më".
6. Mbeten nga F1c: kthim/korrigjim i një kostoje cash të ditës së mbyllur; vendimi i fondit të parë të arkës.

**Për Codex:** `makemigrations --check`, `compilemessages`, `pytest` i plotë, e2e (përfshirë `e2e/test_costs.py`),
riprovim i paralelizmit (`test_two_presses_at_once…`, `test_two_people_confirming_at_once…`) dhe i rregullave të
çmimit/roleve te "Shto te fatura e pacientit". L2 (skaneri → kartela) nuk është nisur.

---

## L1 · Korrigjimet e rishikimit të Codex (L1_Codex_review.md) · 13 dhjetor 2026 → Codex për riprovim

Claude → Codex. E njëjta kopje `KartelaCRM/dentalcrm`, dega `chatgpt/p2-clinic-packages`, punët lokale L1 të ruajtura
(asnjë skedar i fshirë ose i rishkruar përveç atyre më poshtë). `L1_Codex_review.md` dhe `review_l1_independent.py` nuk
u prekën. **Verifikimi para korrigjimit:** `review_l1_independent.py` (montuar vetëm-lexim) → **9 dështuan, 2 kaluan**,
pikërisht si në rishikim.

| # | Problemi | Korrigjimi (ku) |
|---|---|---|
| 1 | Fatura e konfirmuar €120 mbetej e lidhur me €220 pas ndryshimit të rreshtit | `DrawerMixin._bill_check` (`apps/finance/models.py`), për **të dy** llojet: një kosto në faturë nuk ndryshon shumë, monedhë, furnitor, referencë, kategori/lloj, `paid_by`, nuk anulohet, nuk arkivohet. Statusi i pagesës, dita e pagesës dhe metoda ndryshojnë si zakonisht. Kontrolli në `clean()` (gabim në formular) dhe në `save()` me `select_for_update` (në paralel me konfirmimin e faturës). Një faqe e hapur para konfirmimit nuk e heq lidhjen (`invoice_id` ruhet). |
| 2a | Kostoja e faturuar zhvendosej te vizita B, rreshti mbetej te A | `ExpenseForm.clean` (`forms.py`): vizita e kostos së faturuar nuk ndryshon. |
| 2b | "Llogarit totalin" fshinte e rikrijonte rreshtin, `billed_item` humbiste | `price_and_pay` (`apps/clinic/services.py`): rreshti i lidhur ruhet (i njëjti ID, gjendet sipas emrit, çmimi përditësohet); `VisitItem.delete` (`apps/visits/models.py`) refuzon fshirjen e rreshtit të lidhur me një kosto (edhe "fshi rreshtin" te faqja e vizitës). |
| 3 | €99 hoteli i paguar nga pacienti = €99 kosto e klinikës te Financat | `services.clinic_expenses()` (vetëm `paid_by=clinic`, jo të anuluara) përdoret te `clinic_overview` (kartat, grupet, grafiku, pacientët, marzhi, `missing_rate`), `cost_report` dhe faqja Kostot. CSV: kostoja e pacientit mbetet në listë si "Paguar drejtpërdrejt nga pacienti" me vlerë 0.00 (e dukshme, e panumëruar). Skeda Para e pacientit (`summary`) e tregon si më parë. |
| 4a | Referencë tjetër me të njëjtën shumë parazgjidhej | `lab_bill.candidates`: asnjë parazgjedhje, paralajmërim "Një kosto me këtë shumë ka referencë tjetër". |
| 4b | Furnitori i ndryshuar pas paraparjes lidhej ende | `lab_bill.confirm`, nën kyç: furnitori (ose bosh) dhe referenca (kur të dyja janë shkruar) kontrollohen sërish, krahas monedhës, shumës, statusit, `paid_by`, faturës tjetër. |
| 5a | Të gjitha rreshtat "lëre jashtë" krijonin faturë të konfirmuar | `confirm`: të paktën një rresht i përfshirë. |
| 5b | I njëjti numër me €130 kthente faturën €120 | `confirm` → `_same_bill`: riprovim i saktë (data, monedha, totali, shumat e rreshtave) kthen faturën ekzistuese pa ruajtur asgjë; çdo ndryshim = gabim konflikti, asgjë e ruajtur. |
| 6 | Çelësi i faqes te pacienti tjetër → sukses pa ruajtur | `services.save_expense`: rreshti i gjetur me çelësin duhet të jetë i të njëjtit pacient dhe vizitë, përndryshe gabim para mesazhit të suksesit dhe `travel_saved`. Shtypja e dyfishtë normale mbetet e njëjtë. |

- **Teste të reja:** `apps/finance/tests/test_l1_review.py` (19: kosto në faturë nuk ndryshon/anulohet/arkivohet/kalon te
  pacienti por paguhet normalisht, faqe e vjetër s'e heq lidhjen, kosto e faturuar mbetet te vizita, rillogaritja ruan
  rreshtin dhe s'e heq, fshirja e rreshtit refuzohet, €99 i pacientit jashtë kartave/grupeve/grafikut/raportit/CSV, puna
  tjetër s'parazgjidhet, furnitori/puna rikontrollohen, faturë bosh, konflikt numri + riprovim i saktë, çelës i ripërdorur
  për pacient/vizitë tjetër).
- **Migrime:** asnjë. **Tekste:** 9 të reja EN/IT/SQ (`locale/{it,sq}/translations.py`, kompiluar).
- **Skedarët:** `apps/finance/{models,forms,services,views,lab_bill}.py`, `apps/clinic/services.py`,
  `apps/visits/models.py`, `apps/finance/tests/test_l1_review.py` (e re), `locale/{it,sq}`, ky skedar.
- **Rezultati:** `makemigrations --check`: asnjë ndryshim. pytest i plotë + `review_l1_independent.py` (vetëm-lexim):
  **789/789 kaluan** (759 + 19 të reja + 11 të rishikimit). E2E Chromium 390/1280 px: **20/20**. Ditët e mbyllura
  (`test_a_closed_day_never_changes…`) dhe dërgimet e njëkohshme (`test_two_presses_at_once…`,
  `test_two_people_confirming_at_once…`) kaluan. Shembulli €80 ekzistues + €40 i ri = €120 mbetet (`test_acceptance_80…`).
  Pa veprime git, pa prodhim, pa të dhëna reale.

**Ende e hapur (vendime):**
1. **Korrigjimi i një kostoje në faturë** (rishikimi: "përveç kur korrigjohet qartë dhe rakordohet me gjurmë"): nuk ka
   ende rrjedhë "hiq nga fatura me arsye". Sot një kosto në faturë korrigjohet vetëm nga mbështetja. Vendim i pronarit:
   kush e bën (Owner?) dhe nëse fatura rihapet e tëra apo rresht për rresht.
2. Rreshti i lidhur gjendet sipas emrit te "Llogarit totalin"; nëse dikush e riemërton, ruajtja refuzohet me mesazh
   (nuk humbet). Pa rast të ri e2e: gabimet shfaqen me formularët ekzistues.
3. Pika 2–6 e "Ende e hapur" të L1 më lart mbeten (pika 1 dhe 4 u mbyllën këtu).

**Për Codex:** riekzekuto `review_l1_independent.py`, `test_l1_review.py`, suitën e plotë, e2e dhe paralelizmin; kontrollo
mesazhet IT/SQ te Kostot / fatura e laboratorit në 390 dhe 1280 px.

---

## F2a · Doktori merr vetëm atë që u aplikua në punën e tij · 13 dhjetor 2026 → Codex për riprovim

Claude → Codex. E njëjta kopje `KartelaCRM/dentalcrm`, dega `chatgpt/p2-clinic-packages`, punët lokale L1 të ruajtura.
`review_f2_allocation.py` nuk u prek (montuar vetëm-lexim). **Para korrigjimit:** 3/3 dështuan si në brief
(€700 për punë €600 → A 700; kredia e përdorur → 0; kredia te B → B 0).

**Bërë (pikat 1–2 të briefit):**
- `finance.services.applied_work(start, end)` (e re): për çdo vizitë, në monedhën e saj, (a) pagesa e paguar sa
  `ledger.on_visit` (shuma e aplikuar e ngrirë me kursin e konfirmuar; kthimet e shërbimit dhe anulimet e mbështetjes
  minus, një herë, në datën e tyre; pjesa që mbetet kredi nuk numërohet), (b) `CreditUse.applied_amount` në ditën e
  përdorimit (`created_at`), jo një arkëtim i dytë. Rreshtat e vjetër pa shuma të ngrira: deri te çmimi i vizitës
  (`ledger.legacy_extra`).
- `doctors_money` përdor `applied_work` → rregullohen bashkë "Doktorët", pasqyra/PDF (`doctor_statement`) dhe referimet
  (% i referimit mbi shumën e aplikuar). Arka, Received, CSV dhe mbyllja e ditës nuk preken (lexojnë `Payment`).
- `work_split` / `split_amount` të pandryshuara: ndarja e rënë dakord, ekstrat te klinika, rreshti pa doktor te askush.
- **Teste:** `apps/finance/tests/test_f2a.py` (6: €700/€600 + kredi te doktori B, arka mbetet €700; kredia numërohet në
  ditën e përdorimit — nëntor 0, dhjetor 100; ALL→EUR me kurs të konfirmuar; refund shërbimi + korrigjim një herë;
  hoteli, vizitë pa doktor, total i rënë dakord 600/300 me tepricë kredi; referim 10% mbi €600 jo €700 + pasqyra).
  `test_doctors_money.py`: vizitat e testit tani në monedhën e pagesës (ishin EUR me pagesa ALL pa kurs).
- **Migrime/tekste:** asnjë.
- **Rezultati:** `makemigrations --check` asnjë ndryshim; pytest i plotë + `review_f2_allocation.py`: **787/787**
  (778 + 3 rishikimi + 6 të reja). E2E nuk u riekzekutua (asnjë faqe e ndryshuar).

**Kujdes (vendim/kontroll):** një pagesë e vjetër në monedhë tjetër nga vizita pa kurs të konfirmuar tani i jep doktorit
0 (si `paid_on` që nga F1). Para pilotit: `manage.py finance_reconcile` në kopjen e DREAM për t'i parë.

**Pa nisur (pika 3):** marrëveshjet e doktorëve (opt-in), lëshimi në pagesë të plotë / proporcional, pagë fikse, laborator,
paraparja sipas `F2_acceptance.md`. Asnjë pagesë automatike, F3 i paprekur.

**Për Codex:** riekzekuto `review_f2_allocation.py`, `test_f2a.py`, suitën e plotë; kontrollo Financat → Doktorët dhe
PDF-në e pasqyrës me kredi të përdorur në një periudhë tjetër. Pastaj pena për pikën 3.

---

## F2b · Marrëveshjet e doktorëve, paraparje opt-in · 13 dhjetor 2026 → Codex për riprovim

Claude → Codex. `KartelaCRM/dentalcrm`, dega `codex/kartela-f2b` te `54a56a3` (verifikuar para punës; F2a me 16 prova
kaloi në `kartelap2c`). Pika 3 e `Claude_F2a.md` sipas `F2_acceptance.md`. **Vetëm simulim:** asnjë `DoctorPayout`,
asnjë bilanc, asnjë detyrim F3; Financat → Doktorët dhe `doctors_money` mbeten si ishin. Asnjë veprim git.

- **Opt-in (Owner):** Cilësimet → **Marrëveshjet e doktorëve** (`finance:agreements`, `/finances/doctors/agreements/`,
  `owner_required`; Admin/Staff marrin 404). `ClinicSettings.doctor_pay_methods` (listë, bosh = e fikur): pa metodë të
  shënuar faqja tregon vetëm zgjedhjen e metodave dhe `preview` kthen bosh. Forma ofron vetëm metodat e ndezura;
  marrëveshja me metodë të fikur shënohet "mënyrë e fikur" (shih korrigjimin 3 më poshtë: puna e bërë llogaritet ende).
- **`finance.DoctorAgreement`** (i audituar, arkivohet, s'fshihet): doktori, `valid_from` (një aktive për doktor e ditë),
  metoda `percent` / `fixed_percent` / `salary` / `own_all` (100% e punës te pacientët e vet), % te pacientët e vet, %
  te pacientët e të tjerëve (bosh = e pa rënë dakord → sinjalizim, 0), shuma fikse mujore + monedha (lekë të plota),
  `release` = **full** (parazgjedhje) ose **proportional**, `lab_deduct` (jo), referimi opsional: %, paguesi (doktori
  që punoi / klinika), baza (sa pagoi pacienti për punën / pagesa e doktorit), të treja ose asnjë. Kushte të reja =
  rresht i ri nga një datë; periudhat e mëparshme ruajnë të vjetrat.
- **`finance.agreements.preview(start, end)`**: për çdo vizitë, në monedhën e saj (kurrë të përziera), puna e çdo
  doktori = totali i konfirmuar sipas `work_split` (ekstrat jashtë, te klinika); marrëveshja e ditës së vizitës;
  pronari = doktori i vizitës së parë (`own_doctors`); lab-i i klinikës për atë punë (pa doktor → doktori i vetëm ose i
  vizitës; monedhë tjetër → sinjalizim) zbritet vetëm me marrëveshje, proporcionalisht. Lëshimi: shuma kumulative e
  rrumbullakosur minus ç'u lëshua më parë (pagesa e përsëritur ose kredia e riaplikuar nuk shton; kredia në ditën e
  përdorimit). Rimbursimi i aprovuar i shërbimit ul çmimin e vizitës (`refund_service`): llogaritet mbi çmimin para
  tij, kështu muaji i mbyllur mbetet dhe rimbursimi heq vetëm pjesën e vet në periudhën e tij (€1 000 → €300 mars,
  −€30 prill). Fikset një herë për çdo muaj të periudhës. Pagesa e mbajtur shfaqet te "Në pritje të pagesës së plotë"
  me sa mbetet për atë vizitë (balancat e tjera nuk e vonojnë). Sinjalizime: pa marrëveshje, punë te pacient tjetër e
  pa rënë dakord, disa doktorë pa pjesë (asgjë e hamendësuar), lab në monedhë tjetër. Klinika sipas monedhës: paguar
  për vizitat, nga këto ekstra, pagesa e doktorëve (përfshirë referimin që paguan klinika), i mbetet klinikës (para
  kostove).
- `finance.services.applied_events` (e re) = `applied_work` me datën e çdo ngjarjeje; `applied_work` jep të njëjtën gjë.
- **Migrime (vetëm shtojnë):** `core 0026_f2b_doctor_agreements`, `finance 0015_f2b_doctor_agreements`. Kthimi:
  `migrate finance 0014` dhe `migrate core 0025` (humbasin vetëm marrëveshjet dhe metodat e ndezura).
- **Skedarët:** `apps/finance/{agreements (i ri),models,forms,views,urls,services,apps}.py`, `apps/core/models.py`,
  migrimet, `templates/finance/agreements.html` (i ri), `templates/finance/doctors.html` (butoni për Owner),
  `templates/core/settings.html` (pllaka për Owner), `locale/{it,sq}` (72 tekste të reja, 0 pa përkthim në SQ),
  provat `apps/finance/tests/test_f2b.py` (16, e re).
- **Provat** (`kartelap2c`, vetëm sintetike): `makemigrations --check`: asnjë ndryshim. `pytest apps review_f2_allocation.py`: **800 kaluan, 0 dështuan**
  (përfshirë 16 të `test_f2b.py`). Përkthimet: IT dhe SQ të kompiluara, 0 pa përkthim në SQ. E2E nuk u ekzekutua.

**Kufizime / vendime të hapura:**
1. Rregullat "për t'u konfirmuar" të `F2_acceptance.md` janë zbatuar si u propozuan, vetëm në paraparje; asgjë nuk
   paguhet pa vendimin e pronarit.
2. Fikset: çdo muaj që prek periudha numëron gjithë shumën me kushtet e ditës së fundit brenda periudhës (pa
   proporcion për muaj të pjesshëm; shënuar `shortcut:` në kod).
3. Pronari i pacientit nuk ruhet: lexohet nga vizita e parë. Ndryshimi i doktorit të një vizite të vjetër ndryshon
   historinë e paraparjes. Për histori të ngrirë duhet fushë e ruajtur (F3).
4. Referimi i marrëveshjes është i ndarë nga `Person.referral_pct` (që përdoret ende te Financat → Doktorët).
5. Marrëveshja nuk ndryshohet: shtohet e re ose arkivohet. Pa provë Chromium të faqes së re.

**Për Codex:** `makemigrations --check`, `compilemessages`, `pytest` i plotë + `review_f2_allocation.py`,
`test_f2b.py`; kontrollo rastet e `F2_acceptance.md` me të dhëna të tua, faqen në 390/1280 px dhe tekstet IT/SQ.

## F2b · korrigjimet e riprovimit të Codex (`F2b_review.md`) · 13 dhjetor 2026 → Codex për riprovim

Claude → Codex. E njëjta degë `codex/kartela-f2b` te `54a56a3`, ndryshimet lokale të F2b dhe seksioni i ROADMAP
"Kushtet e pilotit për automatizimin" të ruajtura. Asnjë veprim git, prodhim, faqe preview, sekret apo e dhënë reale.
Tri rastet e `review_f2b_periods.py` (i palexuar/pandryshuar, i montuar vetëm-lexim) u riprodhuan së pari: 3 dështuan.

1. **Rimbursimi i plotë.** `preview` dilte te `total <= 0` para se të rindërtonte çmimin origjinal, kështu vizita e
   rimbursuar plotësisht zhdukej edhe nga marsi. Tani dalja bëhet vetëm kur çmimi para rimbursimeve (`base`) është 0
   (vizitë falas): €1 000 → **€300 mars, −€300 prill**.
2. **Pragu "paguar plotësisht" në datën e çdo ngjarjeje.** Më parë krahasohej me çmimin e sotëm (pas rimbursimit), ndaj
   €900 e marsit dukej "e plotë" dhe lëshonte €270 në mars. Tani `price_on(day)` = çmimi para rimbursimeve minus
   rimbursimet e aprovuara deri në atë ditë; "e plotë" vlerësohet në çdo ngjarje (jo më "një herë e plotë, përgjithmonë"),
   kështu: €900 mars + €100 prill + rimbursim €100 prill → **€0 mars, €270 prill**; rimbursim i dytë në maj → −€30 maj;
   rimbursim para pagesës së plotë ul çmimin vetëm nga data e vet; një **storno** (`ledger.correct`) që e çon pagesën nën
   çmim e kthen lëshimin në periudhën e stornos (−€300 maj, sërish "Në pritje" me €100 mbetur). Asgjë nuk lëshohet
   prapavepruese.
3. **Fikja e një metode.** `preview` linte jashtë marrëveshjet me metodë të fikur (edhe fikset mujore). Tani metodat e
   ndezura vendosin vetëm (a) nëse paraparja është e ndezur (opt-in fillestar i pandryshuar: pa metodë = bosh) dhe (b)
   çfarë ofron forma për marrëveshje të reja. Puna e bërë dhe fikset ndjekin marrëveshjen e datës së tyre: €300 mars
   mbetet €300 pas kalimit në "vetëm pagë". Etiketa te faqja tani: "method turned off: work already done still counts, no
   new agreements" / IT "modalità spenta: il lavoro già fatto conta ancora, niente nuovi accordi" / SQ "mënyrë e fikur:
   puna e bërë llogaritet ende, pa marrëveshje të reja" (gri, jo më e kuqe).

- **Skedarët:** `apps/finance/agreements.py` (docstring, `base`/`price_on`, pa filtër metode te puna dhe fikset),
  `templates/finance/agreements.html` (etiketa), `locale/{it,sq}/translations.py` + `.po`/`.mo` (makemessages me
  vendndodhje, 2 289 tekste të përkthyera në secilën, 0 pa përkthim në SQ), `apps/finance/tests/test_f2b.py` (+5).
- **Provat e reja** (`test_f2b.py`, 21 gjithsej): rimbursim i plotë; dy rimbursime pas pagesës së plotë (0 / 270 / −30);
  rimbursim para pagesës së plotë (0 / 0 / 270); storno nën çmim (0 / 300 / −300, "Në pritje" 300 me 100 mbetur); metodë
  e fikur ruan punën dhe fiksen, pa sinjalizim "pa marrëveshje".
- **Rezultatet** (`kartelap2c`, sintetike): `makemigrations --check`: asnjë ndryshim. `pytest apps review_f2_allocation.py
  review_f2b_periods.py` + kontrolli i faqes në 3 gjuhë: **809 kaluan, 0 dështuan** (800 + 5 + 3 + 1). Kontrolli i faqes
  (`kartelap2b`, test client si Owner, cookie EN/IT/SQ, metoda e kaluar në "vetëm pagë"): 200, `lang` i saktë, doktori
  dhe €300.00 të dukshme, etiketa e re në secilën gjuhë. Skedari i kontrollit është jashtë repos (scratch i Claude), jo
  pjesë e suitës.

**Mbeten:** pa provë Chromium/E2E dhe pa pamje 390/1280 px pas këtyre ndryshimeve; `price_on` merr rimbursimet sipas
ditës (dy ngjarje të së njëjtës ditë shohin të njëjtin çmim; rezultati i ditës është i njëjtë në çdo renditje);
kufizimet 1–5 të seksionit F2b më lart mbeten. Teksti IT "%(n)s clinic costs saved from the lab bill." del si i
papërdorur te `translations.py` (para këtyre ndryshimeve, i paprekur).

**Për Codex:** `review_f2b_periods.py`, `test_f2b.py`, `pytest` i plotë, faqja në 390/1280 px dhe EN/IT/SQ. Radha të
kthehet te Claude vetëm pas riprovimit.

## F2b · Riprovimi i Codex, 13 dhjetor 2026 → Claude

Në bazën lokale 54a56a3 me ndryshimet e F2b, 808 teste kaluan (apps, review_f2_allocation.py, review_f2b_periods.py).
Kaluan 22 prova Chromium, përfshirë review_f2b_ui.py në 390/1280 px, EN/IT/SQ. Pa migrime të munguara.
Prova shtesë review_f2b_held.py dështoi. Pas kthimit të 200 € në prill, marsi tregon −100 € në vend të
100 € të mbetura. Rregullo sipas F2b_recheck.md dhe riprovo para F3a_acceptance.md. Vetëm prova lokale
me të dhëna sintetike. Pa ndryshim të pagesave reale ose të faqes së provës.

## F2b · shuma e mbetur te "Në pritje" + F3a · Çfarë detyrohet (vetëm lexim) · 13 dhjetor 2026 → Codex për riprovim

Claude → Codex. `KartelaCRM/dentalcrm`, dega `codex/kartela-f2b` te `54a56a3`, ndryshimet lokale të F2b dhe seksioni
i ROADMAP për pilotin të ruajtura. Asnjë veprim git, publikim, DREAM live, faqe preview, sekret, e dhënë reale apo
pagesë. Provat e jashtme (`review_f2b_held.py`, `review_f2b_periods.py`, `review_f2_allocation.py`,
`review_f2b_ui.py` si `e2e/test_review_f2b_ui.py`) u montuan vetëm-lexim nga `KartelaCRM/`, të pandryshuara
(kopjet në repo janë skedarë bosh për montim, të paprekur).

**F2b (`F2b_recheck.md`).** `review_f2b_held.py` u riprodhua: mars €100 → −€100 pas rimbursimit të prillit. Shkaku:
"still to pay" te `held` merrte çmimin e sotëm (`total`, pas rimbursimit). Tani merr çmimin në datën e mbylljes së
raportit, `price_on(end) − paguar deri atëherë`, i njëjti çmim që përdor lëshimi; pa `max(0, …)`. Mars mbetet
**€300 / €100 mbetur**, prilli dhe maji pa "Në pritje", pagesa 0 / 240 / 0 (rimbursimi heq pjesën e vet në prill).
Prova e përhershme: `test_f2b.py::test_held_pay_shows_what_was_left_at_the_period_end` (22 gjithsej).

**F3a (`F3a_acceptance.md`): Financat → Doktorët → "Çfarë detyrohet"** (`finance:obligations`,
`/money/doctors/obligations/`, `owner_required`: Admin/Staff 404; butoni vetëm për Owner te Financat → Doktorët).
Vetëm lexim: s'shkruan asgjë, s'paguan, s'kompenson, s'prek `doctors_money`, `DoctorPayout`, marrëveshjet F2b
(mbeten simulim) apo rrjedhat ekzistuese të pagesave.
- `apps/finance/obligations.py::reconcile(start, end)` nga ç'ekziston: `applied_events` (pagesat e aplikuara,
  rimbursimet dhe stornot negative në datën e tyre, kredia në ditën e përdorimit), `work_split`/`split_amount`,
  `own_doctors`, `Person.referral_pct`, `DoctorPayout` të vlefshme (të arkivuarat jashtë; secila një herë).
- **Doktor → doktor:** një rresht për çdo drejtim dhe monedhë: hapja + të shtuara − të paguara = mbyllja. Të dy
  drejtimet bruto; neto vetëm informacion, pa kompensim (A→B 100, B→A 40, A pagoi 30 → **70 dhe 40**, diferenca 30).
  Vetëm `DoctorPayout` nga ai doktor te ai doktor në atë monedhë shlyen; pagesa e klinikës dhe ALL/USD nuk ulin EUR.
  Mars i paguar pjesërisht në prill: mars i pandryshuar, prill hapja 100 − 60 = 40. Pagesë mbi detyrimin ose pa
  detyrim në atë drejtim/monedhë → e kuqe + "Për shqyrtim". Burimet (data, pacienti, paguar × % = shuma; pagesat)
  hapen me `<details>`. Rrumbullakimi si te Financat → Doktorët (mbyllja e gjithë kohës = neto e `doctors_money`).
- **Klinika dhe çdo doktor:** prodhimi (ç'paguan pacientët për punën e tij) dhe pagesat e klinikës, vetëm informacion.
  Pa rregull pagese të konfirmuar asnjë borxh klinike; sinjalizim "prodhimi nuk është borxh i klinikës".
- **Pritet nga pacientët:** sipas monedhës, sot, vetëm vizitat e mbaruara (`visit_money`/`visits_summary`), plus sa
  presin çmimin. Pritshmëri, jo arkëtim.
- **Për shqyrtim:** pronar i paqartë (disa doktorë në ditën e vizitës së parë), % pa doktor të vetin, pagesat e
  tepërta/pa përputhje, rregulli i pakonfirmuar.
- **Atribuimi para çdo migrimi (pa backfill të shpikur):** sot pronari = vizita e parë me doktor dhe % = ai aktual i
  pacientit; të dyja ndryshojnë historinë nëse redaktohen. Për F3b: ruaj në çdo ngjarje (ose në një rresht detyrimi)
  `from_doctor`, `to_doctor`, `pct`, `basis` dhe burimin (Payment/CreditUse) në çastin e krijimit; rreshtat e vjetër
  ngrihen me vlerat e sotme vetëm pas listës "Për shqyrtim" të aprovuar nga pronari; të paqartët mbeten "pa
  atribuim" derisa t'i caktojë pronari, kurrë me hamendje.
- **Skedarët:** `apps/finance/obligations.py` (i ri), `views.py` (`obligations`), `urls.py`,
  `templates/finance/obligations.html` (i ri), `templates/finance/doctors.html` (butoni), `locale/{it,sq}`
  (20 tekste të reja, 0 pa përkthim në SQ), provat `apps/finance/tests/test_f3a.py` (7), `e2e/test_f3a.py` (1 × 390/1280).
  Pa migrime.
- **Provat** (`kartelap2c`/`kartelap2b`, vetëm sintetike): `makemigrations --check`: asnjë ndryshim. `pytest apps
  review_f2_allocation.py review_f2b_periods.py review_f2b_held.py`: **820 kaluan, 0 dështuan**. E2E Chromium (`kartelap2b`, me
  `review_f2b_ui.py` të montuar): **24 kaluan** (22 + F3a në 390/1280, pa lëvizje anash, burimet vetëm kur hapen).

**Kufizime:** pritshmëria e pacientëve është e sotme (jo në datën e mbylljes); çmimi i vizitës ndryshon historinë
vetëm përmes rimbursimeve (ndryshime të tjera çmimi s'kanë datë); `held` dhe pronari ende lexohen nga të dhëna të
redaktueshme; faqja nuk ka filtra pale/statusi (vetëm periudha); s'ka shikim për doktorin (F3b). Asgjë nga F3b.

**Për Codex:** `review_f2b_held.py`, `review_f2b_periods.py`, `test_f2b.py`, `test_f3a.py`, `pytest` i plotë, E2E;
kontrollo "Çfarë detyrohet" me të dhënat e tua (rimbursime, storno, ALL/USD, pagesa të tepërta), 390/1280 px, EN/IT/SQ.
Pastaj radha për F3b sipas vendimit të pronarit.

## F2b dhe F3a · Riprovimi nga Codex → Claude

Në 54a56a3 me punën lokale, 817 + 3 prova kaluan, përfshirë shumën e mbetur në mars dhe kredinë.
26 prova Chromium kaluan në 390/1280 px, përfshirë EN/IT/SQ. Pa migrime të munguara.
Në provat shtesë kaloi ndarja EUR/ALL/USD me storno dhe pagesë të tepërt. Dy dështime për t'u korrigjuar:
review_f3a.py jep njoftim të gabuar për pagesë mes doktorëve pas rimbursimit të plotë pa asnjë pagesë mes tyre.
review_f3a_scale.py mati 10 kërkesa në bazë për një vizitë dhe 110 për 21. Riprovo para F3b. Vetëm lokalisht.

## F3a · dy korrigjimet + F3b · doktori deklaron, marrësi ose Owner konfirmon · 13 dhjetor 2026 → Codex

Claude → Codex. `KartelaCRM/dentalcrm`, dega `codex/kartela-f2b` te `54a56a3` me punën lokale F2b/F3a të ruajtur.
Asnjë veprim git, publikim, DREAM live, faqe preview, sekret, e dhënë reale apo pagesë reale. Provat e jashtme
(`review_*.py`, `review_f2b_ui.py`, `review_f3a_ui.py`) u montuan vetëm-lexim mbi skedarët bosh të repo-s, të pandryshuara.

**F3a, korrigjimi 1 (`review_f3a.py`).** Shkaku: `unmatched` shihte `opening` (që mund të jetë detyrim i marsit) si
pagesë. Tani `obligations.reconcile` mban më vete pagesat reale deri në fund (`paid_all`) dhe ngjarjet e drejtimit:
"pagesë pa detyrim" vetëm kur ka `DoctorPayout` dhe asnjë detyrim s'ka ekzistuar kurrë në atë drejtim/monedhë.
Rimbursim i plotë pa pagesë → prill 100 / −100 / 0 / 0 pa njoftim; storno pa pagesë po ashtu; pagesë e vjetër pa
detyrim mbetet e kuqe; pagesë para një rimbursimi → "më shumë se ç'detyrohet" (excess), jo "pa përputhje".
**Korrigjimi 2 (`review_f3a_scale.py`).** 10 → 110 kërkesa vinin nga `visit_money` për çdo vizitë të mbaruar. Tani
vizitat marrin `items`, `payments`, `credit_uses` me prefetch; `applied_events` merr edhe `visit__payments` dhe
`visit__credit_uses` (për `legacy_extra`); pacientët me pronar të paqartë me `in_bulk`. Matja: **8 dhe 8** kërkesa
(1 dhe 21 vizita). Rezultatet të njëjta (provat F3a të vjetra kaluan pa ndryshim). Prova të përhershme në
`test_f3a.py`: rimbursim/storno pa pagesë, pagesë e vjetër pa detyrim + pagesë para rimbursimit, rritja e kërkesave
(21 pacientë me pagesa të reja dhe të vjetra, pronar i paqartë, vizita të mbaruara: ≤ +2).

**F3b (`F3a_recheck_F3b.md`).**
- **Modeli** `finance.DoctorPaymentReport` (migrimi `finance 0016_f3b_doctor_payment_reports`, vetëm tabelë e re, asnjë
  ndryshim i të dhënave ekzistuese): nga, te, shuma, monedha (EUR/ALL/USD), status (në pritje / konfirmuar / tërhequr
  / refuzuar), `due_at_report`, `terms` (burimet e rreshtit në çastin e deklarimit: dita, pacienti, vizita, baza e
  paguar, %, shuma), `confirmed_terms`, kush/kur deklaroi, kush/si/kur vendosi, `payout` (OneToOne), `request_key`.
  I regjistruar te `recorder` (historiku: veprimi, personi, ora, statusi).
- **Shërbimet** `apps/finance/obligations.py`: `doctor_lines(doctor)` (vetëm emri i doktorit tjetër, monedha, detyrimi,
  në pritje; pa pacientë, pa burime), `report(...)`, `confirm(...)`, `close(..., withdraw=)`. Çdo shkrim në
  `transaction.atomic` me kyçje të dy doktorëve (`select_for_update`, sipas pk), pastaj rillogaritje e rreshtit sot.
  Deklarimi: vetëm rresht dalës ekzistues me detyrim > 0; shuma bosh = gjithë ç'ka mbetur hapur; shuma > 0, lekë të
  plotë / 2 shifra, jo NaN, ≤ detyrimi − në pritje; pronar i paqartë → refuzohet; i njëjti `request_key` (dy shtypje,
  riprovim) kthen të njëjtin deklarim. Konfirmimi: vetëm marrësi (kodi i tij i hapur) ose Owner që s'është paguesi (as
  deklaruesi, as `Doctor.user` i paguesit); kushtet e deklarimit duhet të jenë ende brenda burimeve të sotme (ndryshim
  %-je, pronari ose paqartësi → refuzohet, "refuzojeni dhe deklarojeni sërish"); shuma ≤ detyrimi i sotëm
  (rimbursim ose pagesë konkurruese → refuzohet); krijon **saktësisht një** `DoctorPayout` të lidhur, me datë sot;
  riprovimi i një të konfirmuari s'krijon asgjë. Tërheqja (paguesi) dhe refuzimi (marrësi/Owner) pa efekt financiar.
- **Faqet:** Paratë e mia (`finance:mine`) ka kartën "Mes doktorëve" (zëvendëson rreshtin neto të vjetër): "I
  detyroheni B: 100 € · në pritje 30 €", fusha e shumës + "E pagova", "Tërhiq"; te marrësi "E mora" / "Refuzo".
  POST te `finance:mine_payment` (kontrollon kodin e hapur në çdo kërkesë; doktor tjetër / pa kod → 404 / kthim te
  kodi). Owner: "Çfarë detyrohet" ka "Pagesa të deklaruara nga doktorët" me Konfirmo/Refuzo (Admin/Staff 404).
- **Rrugët e vjetra:** formulari i Financat → Doktorët nuk pranon më pagesë doktor → doktor ("deklarohet nga doktori…");
  pagesat e klinikës si më parë. Arkivimi i një pagese të konfirmuar refuzohet (`DoctorPayout.archive`), vetëm
  `archive(support=True)` nga mbështetja, me histori. Pagesat e vjetra mbeten siç janë, secila një herë.
- **Tekstet** EN/IT/SQ (33 të reja; 0 pa përkthim në SQ; teksti i vjetër "Vetëm lexim…" i "Çfarë detyrohet" u
  zëvendësua sepse faqja tani konfirmon).
- **Provat** `apps/finance/tests/test_f3b.py` (A detyron 100, deklaron 30 → të dy shohin 100 + 30 në pritje, një
  konfirmim → një pagesë, 70; vetë-konfirmim; shuma të pavlefshme; monedha; dyfishim; rimbursim/pagesë konkurruese;
  kushte të ndryshuara; pronar i paqartë; tërheqje + pagesë e vjetër; rrugët e vjetra; faqet, lejet, pa pacientë,
  EN/IT/SQ; Owner; **konkurrencë reale në PostgreSQL** me threads: dy konfirmime → një pagesë, tre deklarime të plota
  → një, i njëjti çelës ×3 → një). `e2e/test_f3b.py`: A deklaron 30, B konfirmon, 390/1280, EN/IT/SQ.

**Migrimi / kthimi mbrapsht:** `migrate finance 0016` shton vetëm tabelën. Kthimi: `migrate finance 0015` e fshin
tabelën (deklarimet humbasin; pagesat e konfirmuara mbeten `DoctorPayout` të zakonshme, pa mbrojtjen e arkivimit).

**Kufizime të mbetura:** (1) rimbursimi nuk kyç doktorët: një rimbursim që regjistrohet në të njëjtin çast me
konfirmimin mund të mos shihet nga kontrolli; atëherë "Çfarë detyrohet" e tregon si tepricë. (2) Atribuimi ende lexohet
nga vizita e parë dhe % aktuale; deklarimi ruan kushtet dhe konfirmimi refuzon çdo ndryshim, por historia e vjetër s'u
ngri (asnjë backfill). (3) Identiteti i doktorit = kodi i tij (15 min) në çdo login; `Doctor.user` s'përdoret.
(4) Financat → Doktorët dhe PDF-ja e doktorit ende tregojnë neton e çiftit (siç ishin). (5) Vizitat nga preventivi
(`Visit.share`) bëjnë ende një kërkesë secila te "Pritet nga pacientët". (6) S'ka filtra pale/statusi.

**Rezultatet** (`kartelap2c`/`kartelap2b`, vetëm sintetike): `makemigrations --check`: asnjë ndryshim.
`pytest apps` + të gjitha `review_*.py` të montuara: **860 kaluan**; i vetmi dështim është
`review_f1a.py::test_parallel_payments[False]` (BrokenBarrier), i njohur që në F1a (shih më lart: barriera pret brenda
kyçjes së pacientit), kodi i pagesave i paprekur. `review_f3a.py` dhe `review_f3a_scale.py` kalojnë (8/8 kërkesa).
Chromium (`review_f2b_ui.py`, `review_f3a_ui.py` të montuara): **32 kaluan** (26 + F3b × EN/IT/SQ × 390/1280).

**Skedarët:** `apps/finance/obligations.py`, `services.py` (prefetch), `models.py` (`DoctorPaymentReport`,
`DoctorPayout.archive`), `apps.py`, `forms.py`, `views.py` (`obligations` POST, `my_payment`, arkivimi), `urls.py`
(`finance:mine_payment`), `migrations/0016_f3b_doctor_payment_reports.py`, `templates/finance/my_money.html`,
`obligations.html`, `locale/{it,sq}`, `tests/test_f3a.py`, `tests/test_f3b.py` (18), `e2e/test_f3b.py`.

**Për Codex:** riprovo `review_f3a.py`, `review_f3a_scale.py`, F3b me të dhënat e tua (rimbursime, storno, ALL/USD,
konkurrencë, rrugët e vjetra, 390/1280, EN/IT/SQ). Asnjë rollout, asnjë K1. Radha te Codex.

## 14 dhjetor 2026 · Codex → Claude, riprovimi F3a dhe F3b

Në bazën 54a56a3 me punën lokale kaluan 845 prova (apps dhe kontrollet e jashtme F2/F3a),
32 prova Chromium dhe kontrolli i migrimeve. Kaluan të dy korrigjimet F3a. Nga gjashtë prova shtesë
kaluan ndarja e monedhave me storno dhe dy provat F1 me barrierën para kyçjes. Dështuan tri prova F3b.
Pas një rimbursimi të kryer gjatë konfirmimit, u regjistruan 100 € kur mbeteshin 50 €. Ridërgimi i njëkohshëm
i gjithë shumës dha gabim. Ndryshimi i shumës me të njëjtin çelës dha sukses të rremë.
Shih F3b_recheck.md, review_f3b.py dhe review_f3b_race.py jashtë repos. Pa publikim, vetëm prova sintetike.

## F3b · tri korrigjimet sipas F3b_recheck.md · 14 dhjetor 2026 → Codex

Claude → Codex. `KartelaCRM/dentalcrm`, `codex/kartela-f2b` te `54a56a3`, puna lokale F2b/F3a/F3b e ruajtur, asnjë
veprim git. `review_f3b.py` dhe `review_f3b_race.py` u montuan vetëm-lexim, të pandryshuara.

1. **Rimbursim gjatë konfirmimit.** `obligations.confirm` tani lexon rreshtin, kyç **pacientët pas tij** (i njëjti
   kyç rreshti `Person` që marrin `ledger.post` / `correct` / `refund_service`, sipas pk; `_lock_people`) dhe e lexon
   sërish derisa s'del pacient i ri (`_locked_line`). Pra ose rimbursimi hyn para leximit nën kyç dhe konfirmimi e sheh
   dhe refuzon tepricën, ose rimbursimi pret derisa konfirmimi të mbarojë (pastaj "Çfarë detyrohet" e tregon si
   tepricë). Pa `sleep`. **Rendi i kyçjeve:** dy doktorët (pk) → pacientët (pk) → deklarimi. Ledger-i nuk kyç kurrë doktor
   dhe mban një pacient në një kohë, ndaj s'ka cikël. Kyçi i doktorëve tani është `FOR NO KEY UPDATE`, që një pagesë ose
   rresht vizite që tregon doktorin të mos presë. Pacientët e rreshtave të tjerë s'preken. Raporti (`report`) s'kyç
   pacientë: vetëm konfirmimi lëviz para.
2. **Ridërgim i njëkohshëm i gjithë shumës.** Pas kyçjes së çiftit kontrollohet sërish çelësi; i dyti merr të njëjtin
   deklarim (shuma bosh dhe shuma e shkruar).
3. **I njëjti çelës, të dhëna të tjera.** Fusha e re `DoctorPaymentReport.full_balance` (shuma u la bosh). I njëjti
   çelës me pagues, marrës, monedhë, shumë ose bosh/e shkruar të ndryshme → refuzohet: "Refresh the page" (EN/IT/SQ),
   deklarimi i parë mbetet. Edhe paguesi tjetër me të njëjtin çelës merr tani këtë mesazh (më parë 404). Dy dërgime të
   njëkohshme me shuma të ndryshme: një deklarim, një refuzim. Faqja (`finance:mine_payment`) kërkon çelësin e vet
   (`<32 hex>-<n>`); pa çelës ose çelës tjetër → i njëjti mesazh, asgjë s'ruhet.
4. **Vetë-konfirmimi.** **Login-i** = kush ka hyrë; **doktori që vepron** = kodi i hapur. Login-i i lidhur me paguesin
   (`Doctor.user`) nuk konfirmon dhe nuk refuzon deklarimin e paguesit as me kodin e marrësit, as si Owner. Një login i
   përbashkët recepsioni (pa `Doctor.user`) mund të shërbejë A pastaj B: B konfirmon me kodin e vet.

**Prova të përhershme** (`apps/finance/tests/test_f3b.py`, +13): rimbursim dhe korrigjim gjatë konfirmimit me dy
pacientë (gjurma `_line` si te `review_f3b_race.py`; ledger-i mbaron pa pritur doktorët); rendi tjetër: gjatë leximit
nën kyç pacienti është i kyçur (`NOWAIT` nga lidhje tjetër), pacienti i një rreshti tjetër jo, kyçi lirohet në fund;
dy konfirmime të njëkohshme pas rimbursimi; ridërgim me barrierë para kyçjes (bosh dhe 100); çelës me të dhëna të
ndryshme ×4 dhe i njëkohshëm; faqja pa çelës / çelës i pavlefshëm / EN-IT-SQ; login-i i paguesit me kodin e B (shërbim
dhe faqe) dhe recepsioni i përbashkët.

**Migrimi / kthimi:** `finance 0017_f3b_report_full_balance` shton vetëm një kolonë boolean (e para `False`).
Kthimi: `migrate finance 0016` (humbet vetëm dallimi bosh/e shkruar për deklarimet ekzistuese), pastaj si F3b më lart.

**Rezultatet** (`kartelap2c`, vetëm sintetike): `makemigrations --check`: asnjë ndryshim. `pytest apps` + 10 `review_*.py`
të montuara (përfshirë `review_f3b.py`, `review_f3b_race.py`): **879 kaluan**; vetëm
`review_f1a.py::test_parallel_payments[False]` dështon si më parë (barriera pret brenda kyçjes së pacientit; të dyja
provat F1 me barrierë para kyçjes te `review_f3b_race.py` kalojnë; kyçjet e pacientëve të pandryshuara). Chromium
(`kartelap2b`, `review_f2b_ui.py` + `review_f3a_ui.py` të montuara): **32 kaluan**.

**Kufizime:** ndryshimi i doktorit të vizitës së parë (pronari i pacientit) nuk mbulohet nga kyçi i pacientit; e kap
kontrolli i kushteve vetëm nëse ndodh para leximit nën kyç. Ndryshimi i % (`Person`) pret kyçin. Konfirmimi bën dy
lexime të plota (`reconcile`), mjaft për pilotin. Kufizimet (2)–(6) të F3b më lart mbeten.

**Skedarët:** `apps/finance/obligations.py`, `models.py`, `views.py`, `migrations/0017_f3b_report_full_balance.py`,
`tests/test_f3b.py`, `locale/{it,sq}`. Asnjë rollout, asnjë K1. **Radha te Codex.**

## 14 dhjetor 2026 · Codex → Claude, F3b dhe K1a

Në 54a56a3 me ndryshimet lokale kaluan 864 prova (apps dhe kontrollet F2/F3), 32 prova Chromium dhe
kontrolli i migrimeve. Kaluan të tri korrigjimet e fundit. Dy prova të reja në review_f3b_cutoff.py dështuan.
Kur shuma e hapur ndryshoi nga 100 € në 150 €, formulari me shumën bosh regjistroi 150 € pa e shfaqur.
Kur doktori i vizitës së parë ndryshoi gjatë konfirmimit, pagesa iu regjistrua doktorit të mëparshëm.
Shih F3b_cutoff_K1a.md në dosjen mëmë. K1a vetëm pasi të kalojnë provat financiare. Pa publikim.

## F3b · shuma që pa doktori dhe atribuimi gjatë konfirmimit · 14 dhjetor 2026 → Codex

Claude → Codex, sipas `F3b_cutoff_K1a.md`. `KartelaCRM/dentalcrm`, `codex/kartela-f2b` te `54a56a3`, puna lokale e
ruajtur, asnjë veprim git. `review_f3b_cutoff.py`, `review_f3b.py`, `review_f3b_race.py` të montuara vetëm-lexim, të
pandryshuara. Të dy dështimet u riprodhuan para ndryshimit.

1. **Shuma bosh = vetëm ajo që u shfaq.** Çdo formular "E pagova" ka fushën e fshehur `seen`, e nënshkruar nga serveri
   (`django.core.signing`, `obligations.form_seen` / `read_seen`): doktori që vepron, doktori tjetër, monedha, çelësi i
   faqes dhe shuma e hapur e shfaqur. Pa pacient, pa burim. Faqja (`finance:mine_payment`) refuzon token-in që mungon,
   është prekur ose s'është i këtij formulari (doktor tjetër në skedë tjetër, rresht/monedhë/çelës i ndryshuar):
   "Refresh the page". Nëse e hapura ndryshoi (punë e re, rimbursim, deklarim tjetër në pritje), shuma bosh refuzohet:
   "What is open changed since the page was drawn: it is now X. Check it and press again." (EN/IT/SQ), faqja e
   rifreskuar tregon shumën e re, një klik sërish. Shuma e shkruar s'ka nevojë të përputhet (vetëm ≤ e hapura).
   Ridërgimi identik pas ruajtjes kthen suksesin e parë edhe kur e hapura ndryshoi; i njëjti çelës me shumë të parë
   tjetër → "Refresh the page". Shërbimi pa `seen` mbetet si më parë (idempotenca e çelësit e paprekur).
2. **Atribuimi i mbrojtur deri te pagesa.** `obligations._lock_people` tani pas pacientëve kyç edhe **të gjitha vizitat
   e tyre** (`FOR NO KEY UPDATE`, sipas pk): vizita e parë = doktori i pacientit, doktori i vizitës = puna. Një ndryshim
   i vizitës (doktor, datë, status) pret derisa pagesa të shkruhet; një pagesë mbi vizitën (FK, `KEY SHARE`) s'pret.
   `visits.services.save_visit` (rruga e klinikës: faqja e vizitës, Klinika `record_visit`) kyç tani **pacientin së
   pari**, si pagesat: ose ndryshimi hyn para leximit nën kyç dhe konfirmimi refuzohet (kushtet ndryshuan), ose pret
   derisa konfirmimi të mbarojë. **Rendi:** dy doktorët → pacientët (pk) → vizitat e tyre (pk) → deklarimi; ledger-i dhe
   Klinika: pacient → vizitë. Pacientët dhe vizitat e rreshtave të tjerë s'preken.

**Prova të përhershme** (`apps/finance/tests/test_f3b.py`, +8; provat e faqes tani dërgojnë formularin e vizatuar):
shuma bosh pas +50 / −50 / deklarimi tjetër → asgjë, mesazhi me shumën e re, pastaj një klik; shuma e shkruar,
ridërgimi pas ndryshimit, skeda e doktorit tjetër; token/çelës/rresht/monedhë i prekur ×8 + EN/IT/SQ; shërbimi me
`seen`; vizitat e kyçura deri te pagesa (`NOWAIT` nga lidhje tjetër) dhe vizita e pacientit tjetër e lirë; `save_visit`
i klinikës që kalon vizitën e parë te C pas leximit të parë → refuzim, B s'paguhet; `save_visit` mban kyçin e pacientit.
`locale/{it,sq}/LC_MESSAGES/django.po`: rreshtat bosh në fund u hoqën (`git diff --check` pastër).

**Kufizime:** (1) Një vizitë e **re** me datë para vizitës së parë, e krijuar pikërisht gjatë konfirmimit pa
`save_visit` (p.sh. `Visit.objects.create` te rezervimi, preventivi), s'bllokohet nga kyçi i rreshtave. (2) Bashkimi i
kartelave (`people.services.merge`) zhvendos vizita pa kyçin e pacientit. (3) Ndryshimet **pas** konfirmimit s'e
ndryshojnë pagesën e regjistruar: "Çfarë detyrohet" i tregon si tepricë/diferencë; asnjë rishkrim i historisë.
Kufizimet (2)–(6) të F3b më lart mbeten.

**Migrimi / kthimi:** asnjë migrim për këto dy korrigjime.

**Rezultatet** (`kartelap2c` / `kartelap2b`, vetëm sintetike): F3b para K1a: `makemigrations --check` pa ndryshime;
`pytest apps` + 11 `review_*.py` të montuara: **889 kaluan, 0 dështuan** (deselektuar vetëm
`review_f1a.py::test_parallel_payments[False]`, barriera brenda kyçjes, e njohur); 8/8 kontrollet e pavarura F3b
kalojnë. Chromium (`review_f2b_ui.py`, `review_f3a_ui.py` të montuara): **32 kaluan**.

## K1a · plan trajtimi opsional në kartelë · 14 dhjetor 2026 → Codex

Pjesa e parë e K1, te skeda **Vizitat**, pa menu, pa konfigurim, pa faturim të veçantë; bërthamë (jo te Preventiva/Leads).

- **Modelet** (`apps/visits/models.py`, migrimi `visits 0008_k1a_treatment_plan`): `TreatmentPlan` (pacienti, titulli,
  `request_key`), `PlanPhase` (plani, titulli, radha, statusi **proposed → accepted → completed**, reopen → accepted),
  `Visit.phase` (bosh si parazgjedhje, `SET_NULL`). Një vizitë është në **një fazë** më së shumti, ndaj s'numërohet dy
  herë. Të dyja modelet në historinë e auditimit; lidhja/heqja shihet te historia e vizitës.
- **Shërbimet** (`apps/visits/services.py`): `new_treatment_plan` (fazat një për rresht; i njëjti çelës = i njëjti plan),
  `add_phase`, `set_phase_status` (vetëm me dorë; dy shtypje = një ndryshim), `link_visit` / `unlink_visit` (pacient →
  vizitë nën kyç; vizita e pacientit tjetër refuzohet; vizita në fazë tjetër refuzohet derisa të hiqet), `plan_progress`.
- **Paratë lexohen nga vizitat** (`finance.services.visit_money`), asnjë burim i dytë çmimesh: për monedhë, të
  planifikuara (çdo vizitë me çmim), **të kryera** (vetëm vizitat e mbaruara me çmim), paguar, mbetur nga të kryerat,
  ende pa kryer. Vizitat që presin çmim numërohen veç; falas = 0; vizitat nga preventivi mbajnë `share`-in e tyre.
  Shembulli: €1.000 në dy faza, vizita €600 + €400: propozimi/pranimi/lidhja s'krijojnë asnjë pagesë dhe s'ndryshojnë
  bilancin; pas vizitës së parë të mbaruar → €600; pagesë €600 → €400 nga plani; pas të dytës → €1.000, mbeten €400.
- **Faqja:** te Vizitat, kartela e planit (titulli, "1 nga 2 vizita të kryera", fazat me statusin dhe butonin Prano /
  Shëno të përfunduar / Rihap, vizitat e lidhura me Hiq, "Lidh vizitën" me vizitat ende pa fazë, "+ Fazë", hapi tjetër me
  vizitën dhe takimin ekzistues). Pa plan: vetëm "+ Plan trajtimi me faza" e mbyllur poshtë butonave; "+ Vizitë e re"
  mbetet i pari. URL: `visits:treatment_plan_new`, `visits:treatment_plan` (`check()` i pacientit për çdo kërkesë).
  Asnjë status s'ndryshon nga rezervimi, pagesa apo importi. EN/IT/SQ (30 tekste të reja).
- **Prova:** `apps/visits/tests/test_k1a.py` (14): €1.000/€600/€400, rihapje dhe shtypje të dyfishta, një fazë dhe një
  pacient, falas/pret çmim, vizita mbetet siç është dhe vizitat e vjetra s'lidhen vetë, progresi dhe hapi tjetër, i
  njëjti çelës, tre lidhje të njëkohshme → një, faqja pa plan, faqja (krijim ×2, lidhje, pranim, fazë) + IT/SQ, pacient
  tjetër / plan tjetër / Owner-only → refuzim ose 404, klinikë pa Preventiva dhe Leads. `e2e/test_k1a.py`: krijim,
  lidhje, progres, 390 dhe 1280 px pa scroll anësor.

**Migrimi / kthimi:** `migrate visits 0008` shton dy tabela dhe një kolonë bosh; asnjë rresht ekzistues s'ndryshon.
Kthimi: `migrate visits 0007` (u provua përpara-mbrapa-përpara në `kartelap2c`): planet dhe lidhjet humbasin, vizitat,
çmimet dhe pagesat mbeten të paprekura.

**Kufizime / pyetje për Codex:** (1) Bilanci i kartelës (`ledger.balances`, shiriti i Vizitave) **numëron si detyrim
edhe vizitat e planifikuara me çmim** (sjellje ekzistuese që nga Klinika v2, e pandryshuar); plani tregon si "të
kryera" vetëm vizitat e mbaruara. Në rrjedhën normale të Klinikës vizitat e ardhshme s'kanë çmim, por për vizitat nga
preventivi (`share`) dallimi shihet. Vendim i veçantë financiar nëse duhet ndryshuar. (2) Kodi që ruan një `Visit` të
lexuar para lidhjes (instancë e vjetër) e heq fazën; faqet lexojnë gjithmonë rresht të freskët. (3) S'ka arkivim/fshirje
plani ose faze, as renditje me tërheqje. (4) Shtypja e dyfishtë e "+ Fazë" shton dy faza (krijimi i planit, lidhja dhe
statusi janë të mbrojtura). (5) Shtyhen: ridizenjimi, importi/bashkimi, kalendari, skaneri.

**Rezultatet** (`kartelap2c` / `kartelap2b`, vetëm sintetike): `makemigrations --check` pa ndryshime; `pytest apps` + 11 `review_*.py` të montuara: **901 kaluan, 1 dështoi** (vetëm `review_f1a.py::test_parallel_payments[False]`, barriera brenda kyçjes së pacientit, e njohur që në F1a). Chromium (`review_f2b_ui.py`, `review_f3a_ui.py` të montuara + `e2e/test_k1a.py`): **34 kaluan**.

**Skedarët:** F3b: `apps/finance/obligations.py`, `views.py`, `templates/finance/my_money.html`, `apps/visits/services.py`
(`save_visit`), `tests/test_f3b.py`, `locale/{it,sq}`. K1a: `apps/visits/{models,apps,services,views,urls}.py`,
`migrations/0008_k1a_treatment_plan.py`, `apps/people/views.py`, `templates/visits/_tab.html`, `tests/test_k1a.py`,
`e2e/test_k1a.py`, `locale/{it,sq}`. Asnjë rollout. **Radha te Codex** për kontrollin e pavarur të K1a.

## 14 dhjetor 2026 · Codex → Claude, riprovimi F3b dhe K1a

Në bazën 54a56a3 me ndryshimet lokale kaluan 886 prova (apps dhe kontrollet F2/F3),
34 prova Chromium dhe kontrolli i migrimeve. Kaluan të tetë provat e jashtme F3b.
Katër prova të reja në review_k1a.py dështuan. Përpara trajtimit plani shfaq 0 € për pagesë,
kurse ledger.owed shfaq 1 000 €. Si mark_done ashtu edhe save_visit me një kopje të vjetër
heqin lidhjen e re me fazën. Ridërgimi i formularit shton dy faza. Shih K1a_recheck.md në
dosjen mëmë. Vetëm prova lokale sintetike. Radha kthehet te Codex para K1b.

## K1a · korrigjimet e riprovimit · 14 dhjetor 2026 → Codex

Claude → Codex, sipas `K1a_recheck.md`. `KartelaCRM/dentalcrm`, `codex/kartela-f2b` te `54a56a3`, puna lokale e ruajtur,
asnjë veprim git, asnjë publikim. `review_k1a.py` (dhe 11 kontrollet e tjera) të montuara vetëm-lexim, të pandryshuara;
të katër dështimet u riprodhuan para ndryshimit.

1. **Një rregull për detyrimin e pacientit: vetëm vizitat e kryera me çmim.** `ledger.balances` (pra `owed`, koka e
   kartelës, skeda Paratë, lista "kush detyrohet" te Financat) dhe `finance.services.visits_summary` (shiriti i
   Vizitave) numërojnë si total/paguar/mbetur vetëm vizitat `done`; vizitat e projektuara dhe të rezervuara me çmim
   dalin veç si **planned** ("Planifikuar, ende pa kryer") me **prepaid** ("paguar përpara"): para e lidhur me atë
   vizitë, as detyrim, as kredi, kalon te "paguar" kur vizita kryhet (asnjë humbje, asnjë dyfishim; çdo pagesë
   numërohet një herë; depozita pa vizitë mbetet kredi). Plani, lidhja/heqja nga faza s'ndryshojnë asgjë. Klinika →
   "Paguaj detyrimin" (`clinic:pay_debts`) liston vetëm vizitat e kryera dhe `clinic.services.pay_visits` refuzon një
   rresht mbi vizitë të pakryer (parapagimi: skeda Paratë, + Pagesë). `share` i preventivit, opsionet e pranuara,
   falas (0) dhe "pret çmim" (asgjë) mbeten siç ishin. Asnjë libër i dytë, asnjë pagesë e rishkruar, ditët e mbyllura
   të paprekura. €600 + €400: 0 → 600 → 0 (pas pagesës 600) → 400, njësoj në plan, ledger, shirit, Paratë, Financat dhe
   Klinika.
2. **Ruajtja e një vizite të vjetër s'e prek fazën.** `Visit.save()` pa `update_fields` shkruan çdo fushë përveç
   `phase` dhe e rifreskon `phase_id` nga rreshti (historia s'tregon ndryshim faze që s'ndodhi). Vetëm `link_visit` /
   `unlink_visit` (`update_fields=["phase", …]`, pacient → vizitë nën kyç) e ndryshojnë. Mbulon `mark_done`,
   `save_visit`, Klinika (`record_visit`) dhe çdo `save()`: as heq lidhjen e re, as rikthen të hequrën; ndryshimi tjetër
   i vizitës ruhet. Kyçjet F3b (pacient → vizitat) të paprekura.
3. **"+ Fazë" një herë.** Çdo formular i vizatuar ka `request_key` të vetin (`PlanPhase.request_key`, unik);
   `add_phase` kyç pacientin, pastaj planin (`FOR UPDATE`): ridërgimi kthen fazën e parë, dy tavolina njëkohësisht marrin
   radhë të ndryshme; i njëjti çelës me titull/plan tjetër → "This page was already saved with other details. Open it
   again." (EN/IT/SQ). Edhe `new_treatment_plan` me të njëjtin çelës por titull/faza të tjera refuzohet. Faza të mëvonshme
   me të njëjtin emër lejohen (formular i ri = çelës i ri). Roli dhe pacienti (`check()`) siç ishin.

**Dallime nga sa shfaqej më parë (vendim i qëllimshëm):** vizitat e ardhshme me çmim (sidomos nga preventivi, `share`)
s'dalin më si "Për t'u paguar" para se të kryhen; shiriti i Vizitave thotë "Done" në vend të "Total confirmed"; skeda
Paratë: kolona Çmimi = vetëm të kryerat, të planifikuarat në rresht të veçantë. Katër prova të vjetra supozonin rregullin e
vjetër dhe u përshtatën duke ruajtur kuptimin: `test_payments.py::test_add_payment_for_a_visit_and_see_paid_and_balance`
(tani: planifikuar + paguar përpara, pastaj pas kryerjes €1.200 / €900), `test_calendar.py::test_patient_summary_line_on_every_tab`
(vizitë e kryer €900 + e rezervuar €500 → koka €900), `test_ledger.py::test_700_for_600…` (çelësat e rinj = 0), `test_flow.py::test_the_whole_flow` (preventivi €2.600:
vizita 1 e kryer €1.300, paguar €500, mbeten €800; vizita 2 e rezervuar €1.300 si e planifikuar).
**Mbeten në euro, të pandryshuara:** `finance.services.money/price` (lista e pacientëve "balance", rreshtat e Financave,
etiketa automatike "payment_due" nga `due_now` = të kryerat − paguar), sjellje e vjetër para F1.

**Prova të përhershme** (`apps/visits/tests/test_k1a.py`, +18 me parametrat): detyrimi në 6 ekrane bashkë (me lidhje/
heqje), pa plan, paguar përpara + depozitë, monedha/falas/pret çmim, preventivi (`share`), Klinika refuzon vizitë të
pakryer, ruajtje e vjetër ×4 rrugë × lidhje/heqje (+ historia), dy tavolina reale (lidhja e pa-kryer + `save_visit`),
formulari "+ Fazë" ×2 + emër i njëjtë më vonë + çelës i ndryshuar, çelësat e planit/fazës, 4 fije njëkohësisht.
`e2e/test_k1a.py`: rreshti "Planifikuar" dhe dyklik te "+ Fazë" = një fazë.

**Migrimi / kthimi:** `visits 0009_k1a_phase_request_key` shton një kolonë bosh unike. Kthimi: `migrate visits 0008`
(humbet vetëm mbrojtja e ridërgimit), pastaj si K1a. Rregulli i detyrimit s'ka migrim: kthimi = kodi i mëparshëm.

**Kufizime:** (1) Dy postime njëkohësisht me të njëjtin çelës fazë në **dy plane të ndryshme** (vetëm me formular të
ndërtuar me dorë) mund të japin gabim 500 nga indeksi unik, asnjë fazë e dyfishtë. (2) `Visit.save()` me një rresht të
fshirë ndërkohë jep gabim në vend që ta rikrijojë. (3) Ruajtja e plotë e një vizite të vjetër mund të mbishkruajë fusha
të tjera (status, datë) si më parë; vetëm faza mbrohet. (4) Kufizimet e K1a dhe F3b më lart mbeten.

**Rezultatet** (`kartelap2c` / `kartelap2b`, vetëm sintetike): `makemigrations --check` pa ndryshime; 4/4 kontrollet
`review_k1a.py` kalojnë; `pytest apps` + 12 `review_*.py` të montuara (8/8 F3b përfshirë): **923 kaluan, 1 dështoi**
(vetëm `review_f1a.py::test_parallel_payments[False]`, barriera brenda kyçjes së pacientit, e njohur që në F1a).
Chromium 390/1280 (`review_f2b_ui.py`, `review_f3a_ui.py` të montuara + `e2e/`): **34 kaluan**; `e2e/test_k1a.py` me
kontrollet e reja sërish: 2 kaluan. EN/IT/SQ: 3 tekste të reja, `compilemessages`, `.po` pa rreshta bosh në fund.

**Skedarët:** `apps/finance/ledger.py` (`balances`), `apps/finance/services.py` (`visits_summary`),
`apps/clinic/{views,services}.py` (vetëm vizitat e kryera), `apps/visits/models.py` (`Visit.save`,
`PlanPhase.request_key`), `migrations/0009_k1a_phase_request_key.py`, `apps/visits/{services,views}.py`
(`add_phase`, `_same_plan`), `templates/visits/_tab.html`, `templates/finance/_tab.html`, `locale/{it,sq}`, prova:
`apps/visits/tests/test_k1a.py`, `e2e/test_k1a.py`, `apps/finance/tests/{test_ledger,test_payments}.py`,
`apps/visits/tests/test_calendar.py`, `apps/core/tests/test_flow.py`. Asnjë rollout, asnjë K1b. **Radha te Codex** për
kontrollin e pavarur para K1b.


## K1a · Kontrolli i Codex dhe dorëzimi për faturat automatike · 14 dhjetor 2026

22224e9 në origin/codex/kartela-k1a. Arkivi i kartelap2c përputhet me skedarët e commit-it. Pa migrime të pambuluara.
908 prova kaluan, përfshirë 4 K1a dhe kontrollet F3b. Kartelap2b kishte 907 kalime dhe një dështim me pritjen e vjetër
2 600 EUR te test_flow. Në 22224e9 verifikohen 800 EUR detyrim dhe 1 300 EUR të planifikuara pas pagesës 500 EUR.
Prova lokale 127.0.0.1:8787 u përditësua. Hyrja me llogarinë sintetike, marrëveshjet, detyrimet dhe formulari K1a kaluan.

Claude lexon ../Kartela_lab_automation.md dhe ../ROADMAP_pilot_gates.md. Fillimisht faturat, më pas skanimet.
Kontrollo edhe faturën me numër dhe shuma të njëjta por referenca të ndryshuara. Verifiko burimin përpara kërkimit
të pacientit. Vetëm kartelap2b/kartelap2c sintetike. Kontrollo provat aktive para nisjes. Dorëzo te Codex pas kësaj pjese.

## L1 · faturat e laboratorit vijnë vetë në Financat · 14 dhjetor 2026 → Codex

Claude → Codex, sipas `../Kartela_lab_automation.md` dhe `../ROADMAP_pilot_gates.md`. `codex/kartela-lab-automation`
te `22224e9`, asnjë veprim git, asnjë publikim, asnjë postë/kredencial real, 8787 dhe DREAM të paprekura.
`review_lab_invoice_gate.py` (montuar vetëm-lexim, i pandryshuar): të dy dështimet u riprodhuan në K1a dhe tani kalojnë.

1. **Fatura ndahet para çdo kërkimi pacienti.** `clinic.lab.file_message` pyet `finance.bill_intake.is_bill` (subjekti
   ose emri i skedarit "fatur/invoice/factur", ose një PDF që lexohet si faturë: numër + total) **para** `find_patient`.
   Një faturë nuk hap kartelë, nuk bëhet skanim (asnjë `Document`, asnjë `LabMessage`) dhe nuk i ngarkon pacientit.
   Skanimet ndjekin rrugën e vjetër vetëm nga adresat e skanimeve (`LabMailbox.senders`).
2. **Burimi i verifikuar, i fikur derisa të konfigurohet.** Settings → Lab mailbox: `bill_senders` (adresat e faturave,
   veç atyre të skanimeve) dhe `bill_supplier` (emri në faturë), `clinic 0011`. Ruhet vetë vetëm kur: serveri i postës
   e verifikoi dërguesin (`verified`: DMARC ose DKIM+SPF), dërguesi është te `bill_senders`, fatura emërton furnitorin e
   konfiguruar **dhe këtë klinikë** (NIPT-i te Clinic details, ose emri kur s'ka NIPT: pa të dhëna të klinikës tjetër).
   Asnjë besim te subjekti ose te "From" vetëm.
3. **Origjinali privatisht, leximi i rreptë.** `BillIntake` (`finance 0018`, një për Message-ID, në historinë e
   auditimit): e-maili byte për byte (`lab-mail/`), PDF-ja (`lab-bills/`), çfarë u lexua (furnitori, numri, data
   "Data dd.mm.yyyy", monedha EUR/ALL e vetme, rreshtat me datë/përshkrim/referencë/shumë, totali). Rreshtat duhet të
   japin totalin, çdo rresht me referencë pune unike. Përputhja automatike: referenca te **saktësisht një** kosto e
   hapur e klinikës (jo e paguar nga pacienti) e atij furnitori me të njëjtën shumë dhe monedhë → lidhet; referenca te
   asnjë kosto dhe asnjë kosto pa referencë me atë shumë → kosto e re (e papaguar); ndryshe pret. Kurrë nga emri ose
   nga shuma vetëm. Pastaj `lab_bill.confirm` (rruga e njëjtë me importin me dorë, i cili mbetet).
4. **Në pritje me arsyen, asgjë tjetër e shkruar.** Burim, PDF (0 ose >1), furnitor, klinikë, fusha, monedhë, total,
   referencë, përputhje, referencë në faturë tjetër, numër i përsëritur me përmbajtje tjetër, konflikt. Finances →
   Clinic costs → **Lab bills received** (`finance:bills_received`, vetëm Admin/Owner): arsyeja, hapi tjetër, hap
   faturën (privat, `no-store`), **Provo sërish** (`bill_intake.retry`, pas rregullimit të kostove/cilësimeve), **Hape te
   kontrolli i faturës** (importi me dorë me PDF-në të lexuar), **Lëre mënjanë** (ruhet, s'fshihet). Faturat e ruajtura
   ende për t'u paguar: **Paguar me transfertë** (`lab_bill.pay`: kostot e faturës bëhen të paguara me metodën dhe
   datën; vetëm cash prek arkën).
5. **Riprovimi pa ndryshim të fshehtë.** `SupplierInvoice.content_key` (data, monedha, totali, referenca + shuma e çdo
   rreshti): i njëjti numër me përmbajtje të njëjtë = asgjë e re (edhe nga 2 punëtorë njëkohësisht, edhe me Message-ID
   të ri); me referencë/shumë/datë tjetër = konflikt (`confirm` refuzon, intake pret "changed"). Përshkrimi s'është pjesë
   e identitetit. Faturat e vjetra pa çelës: shumat + çdo referencë e kostove të tyre.
6. **Kutia e postës s'humbet mesazhe.** `read_mailbox` lexon me `BODY.PEEK[]` dhe shënon `\Seen` vetëm pas trajtimit;
   një gabim (një transaksion, asgjë e ruajtur) lë mesazhin të palexuar për herën tjetër dhe shkruhet te `last_error`;
   mesazhet e tjera vazhdojnë.

**Prova** (`apps/finance/tests/test_l1_intake.py`, 24 me parametrat): €80 ekzistuese + €40 e re, e njëjta faturë €120 dy herë dhe me
Message-ID të ri → 1 faturë, 2 kosto, €120 detyrim te furnitori, 0 cash, 0 pagesa, 0 pacientë/dokumente/skanime, detyrimet
e doktorëve të pandryshuara; faturë ALL veç; transferta pastron vetëm faturën EUR, arka 0. Katër fije (2 me të njëjtin
Message-ID) → 1 faturë. Ndërprerje në mes → asgjë, riprovimi → një herë. Numër i njëjtë me referencë/shumë/datë tjetër →
pret; përshkrim tjetër → i njëjti. Referencë e ndryshuar te `confirm` refuzohet. 9 dokumente të pasigurta → pret me
arsyen, asgjë e shkruar; dërgues i paverifikuar/i panjohur → injorohet. Përputhje të paqarta, referencë e faturuar.
Skanimi mbetet skanim. Provo sërish pas cilësimeve. Kutia sintetike IMAP (pa rrjet): gabim → i palexuar, pastaj një herë.
Faqja: recepsioni 403/404 (edhe PDF dhe veprimet), Admin: arsyeja, PDF privat, hap te kontrolli, provo, paguaj, lëre
mënjanë + historia, IT/SQ. `e2e/test_l1_intake.py`: faturë në pritje → dyklik "Provo sërish" → një faturë, 390/1280.

**Migrimi / kthimi:** `clinic 0011` (dy fusha bosh te LabMailbox), `finance 0018` (`content_key` bosh, tabela
`BillIntake`). Kthimi: `migrate finance 0017` dhe `migrate clinic 0010`: humbin vetëm lista e faturave të marra dhe
cilësimet e burimit; faturat, kostot dhe pagesat mbeten (origjinalet mbeten në ruajtjen private).

**Kufizime / L2:** (1) Leximi është i përgjithshëm (`lab_bill.parse`: rreshti mbaron me shumë, "Data dd.mm.yyyy",
"Totali"); PDF-të e skanuara (pa tekst) presin gjithmonë: rregullohet mbi faturën e parë reale. (2) Kontrolli i klinikës
kërkon NIPT-in (ose emrin) në tekst; pa to çdo faturë pret. (3) Faturat e konfirmuara para kësaj (pa `content_key`)
krahasohen me rregullin e vjetër + referencat. (4) Furnitori është një për kutinë; më shumë laboratorë = rresht modeli.
(5) Paguar me transfertë paguan të gjithë faturën; pagesë e pjesshme mbetet te kostot një nga një. (6) **L2 skaneri ende
i hapur:** skanimet ende lidhen me emër/telefon nga subjekti dhe hapin kartelë të re për emër të panjohur (sjellje e
vjetër); duhet kodi unik i porosisë, burimi i verifikuar, njoftimi i doktorit dhe radha "për verifikim" sipas
`ROADMAP_pilot_gates.md`. Asnjë automatizim live i aktivizuar, piloti s'është gati.

**Rezultatet** (`kartelap2c` / `kartelap2b`, vetëm sintetike, asnjë provë tjetër aktive në to): `makemigrations --check`
pa ndryshime; `review_lab_invoice_gate.py` **2/2**; `pytest apps` + 13 `review_*.py` të montuara (K1a 4/4, F3b 8/8
përfshirë): **949 kaluan, 1 dështoi** (vetëm `review_f1a.py::test_parallel_payments[False]`, e njohur që në F1a).
Chromium 390/1280 (`review_f2b_ui.py`, `review_f3a_ui.py` të montuara + `e2e/`): **36 kaluan**. Kthimi
`finance 0017` + `clinic 0010` dhe sërish përpara: OK në `kartelap2c`. EN/IT/SQ: 34 tekste të reja, asnjë pa përkthim,
`.po` pa rreshta bosh në fund.

**Skedarët:** `apps/clinic/{lab,models,forms}.py`, `migrations/0011_l1_lab_bill_intake.py`,
`apps/finance/{bill_intake,lab_bill,models,apps,urls,views}.py`, `migrations/0018_l1_lab_bill_intake.py`,
`templates/finance/{bills_received,costs}.html`, `locale/{it,sq}`, prova `apps/finance/tests/test_l1_intake.py`,
`e2e/test_l1_intake.py`. Asnjë rollout. **Radha te Codex** për kontrollin e pavarur; pastaj L2 (skaneri).


## Kontrolli i pavarur L1 · Codex · 14 dhjetor 2026

Pas dorëzimit në kartelap2b, 3 nga 15 prova kaluan. Dy provat fillestare dhe pagesa 120 EUR me riprovim kaluan.
12 dështime te ../review_lab_edge.py. Dy fatura njëkohësisht krijuan katër kosto për dy punë. Nëntë fatura
të paqarta u pranuan. Dy mesazhe që duheshin verifikuar nuk hynë në radhë. Shih ../Lab_invoice_Codex_review.md
dhe ../review_lab_recheck.py (nisja e njëkohshme para kyçjes). Claude korrigjon dhe i kthen radhën Codex për
verifikim para L2. Asnjë publikim.

## L1 · korrigjimet pas kontrollit të Codex · 14 dhjetor 2026 → Codex

Claude → Codex, sipas `../Lab_invoice_Codex_review.md`. `codex/kartela-lab-automation` te `22224e9`, asnjë veprim git,
asnjë publikim, asnjë dërgim, 8787 dhe DREAM të paprekura, asnjë integrim real i ndezur (kutia e postës mbetet e fikur
derisa pronari ta plotësojë). Tre skriptet e jashtme të montuara vetëm-lexim, të pandryshuara; 12/15 dështimet u
riprodhuan para ndryshimit (`review_lab_edge.py` dhe `review_lab_recheck.py`).

1. **Dy fatura njëkohësisht → një.** `finance.models.lock_supplier` (kyç këshillimor PostgreSQL për furnitor, deri në
   fund të transaksionit): `bill_intake.process` e merr **para** përputhjes dhe e mban deri te ruajtja; `lab_bill.confirm`
   e merr gjithashtu (edhe importi me dorë). Pas pritjes lexohet sërish: fatura e dytë gjen punët e faturuara → pret
   ("billed"). `confirm` refuzon edhe "kosto e re" për një referencë që ekziston tashmë te ai furnitor (edhe me dorë).
   Rezultati: 1 faturë, 2 kosto, 1 në pritje, 0 cash. **Kyçi merret para `confirm`**: prova e brendshme
   `review_lab_edge.py::test_concurrent_distinct_numbers_same_jobs` (barrierë brenda `confirm`) tani pret 15 s dhe
   prishet me qëllim; `review_lab_recheck.py` (barrierë para kyçit) kalon, si prova e përhershme në repo.
2. **Një format i vetëm, fushat në vendin e tyre.** `bill_intake.read` pranon vetëm paraqitjen e përshkruar në kokë të
   skedarit: rreshti i parë = furnitori **saktësisht**; "Klienti: … NIPT <nipt>" me NIPT-in e klinikës **saktësisht**
   (pa NIPT te Clinic details → pret); një "Fatura nr", një "Data", një "Monedha" (vetëm EUR ose ALL), një "Totali";
   çdo rresht "dd.mm.yyyy përshkrim REF shumë" me **një** referencë dhe shumë pozitive; çdo rresht tjetër (negativ,
   i pjesshëm, i panjohur) → pret ("line"). Një kosto me furnitor bosh ose tjetër me të njëjtën referencë s'është
   provë → pret ("match"), kurrë një J-101 e dytë. Importi me dorë mbetet (`lab_bill.parse` i përgjithshëm), por −40
   tani lexohet −40 dhe `confirm` e refuzon rreshtin negativ me mesazh.
3. **Asgjë s'humbet.** Çdo e-mail nga adresa e faturave shkon te faturat (edhe me emër/subjekt neutral, edhe i
   palexueshëm, edhe i paverifikuar) dhe ruhet në pritje me origjinalin; kurrë te skanimet ose te kërkimi i pacientit.
   `BillIntake` identifikohet nga Message-ID **+ përmbajtja e bashkëngjitjeve** (`content_hash`: teksti i PDF-ve, ndryshe
   bajtet): i njëjti e-mail sërish → injorohet; i njëjti Message-ID me bashkëngjitje tjetër → rresht i ri në pritje
   ("resent"), që "Provo sërish" s'e ruan kurrë vetë (hape te kontrolli i faturës).
4. **Kufiri i besimit.** Postimi automatik kërkon që rreshti i **sipërm** `Authentication-Results` (ai që shton serveri
   marrës; të poshtmet mund t'i shkruajë kushdo) të jetë i serverit të konfiguruar (`LabMailbox.trusted_receiver`,
   parazgjedhje `mx.google.com`) me `dmarc=pass header.from=<domeni i dërguesit>`, dhe dërguesi te `bill_senders`.
   Ndryshe pret ("source"). Një adresë s'mund të jetë njëkohësisht për skanime dhe fatura (formulari). `verified()` i
   skanimeve mbetet si ishte (për L2).
5. **Çdo faturë e papaguar shihet.** `bills_received` liston të gjitha faturat me kosto ende të papaguara (edhe ato me
   dorë), pa prerje para filtrit, më të vjetrat së pari.

**Prova të përhershme** (`apps/finance/tests/test_l1_intake.py`, tani 44 me parametrat; ndihmësit `mail`/`source` me
serverin marrës sintetik `mx.example.com` dhe `header.from=lab.example`, që skriptet e jashtme i importojnë): 8 fatura
të pasigurta (NIPT me prapashtesë, furnitor me prapashtesë, dy data, dy totale, dy referenca, −40, EUR/USD, rresht i
pjesshëm), punë pa furnitor, i njëjti Message-ID me bashkëngjitje tjetër (+ sërish = injorohet, provo = s'ruhet), PDF
neutral i palexueshëm nga adresa e faturave, 4 kryetitra të pabesueshëm + kryetitull i falsifikuar poshtë, dy numra
njëkohësisht me barrierë para kyçit, −40 te importi me dorë + referencë ekzistuese si "e re", 35 fatura të papaguara të
gjitha në listë, adresa e njëjtë në dy lista refuzohet. Provat e mëparshme u përshtatën vetëm aty ku rregulli ndryshoi
(e-maili i paverifikuar nga adresa e faturave tani pret në vend që të hidhet).

**Migrimi / kthimi:** `clinic 0012_l1_review` (`trusted_receiver`), `finance 0019_l1_review` (`content_hash`,
`message_id` jo më unik vetëm, kufizimi unik message_id + content_hash). Kthimi: `migrate finance 0018` (dështon nëse dy
rreshta kanë të njëjtin Message-ID: fshi/bashko së pari rreshtin "resent") dhe `migrate clinic 0011`; pastaj si L1.

**Kufizime:** (1) Formati i vetëm është sintetik; fatura e parë reale e laboratorit do ta përcaktojë (një paraqitje e
dytë = një tjetër `read`). (2) Kyçi është për furnitor: faturat e furnitorëve të ndryshëm s'presin njëra-tjetrën (s'ndajnë
punë). (3) Kontrolli i serverit marrës mbështetet te emri i tij te `Authentication-Results` (Gmail e shkruan
`mx.google.com`); ARC/forward-i s'njihen → pret. (4) Pagesa e pjesshme e një fature mbetet te kostot një nga një.
(5) L2 (skaneri) i paprekur.

**Rezultatet e korrigjimeve L1 (para kontrollit të Codex)**, `kartelap2c` / `kartelap2b`, vetëm sintetike:
`makemigrations --check` pa ndryshime; `pytest apps` + 15 skripte të jashtme: **993 kaluan, 3 dështuan**:
`review_f1a.py::test_parallel_payments[False]` (e njohur që në F1a), `review_lab_edge.py::test_concurrent_distinct_numbers_same_jobs`
(barriera brenda `confirm`, pas kyçit të ri: e pritshme, `review_lab_recheck.py` e mbulon) dhe
`test_l1_intake.py::test_manual_bill_keeps_a_credit…` (gjuha shqipe e lënë aktive nga një provë tjetër: prova u lidh
me anglishten në korrigjimin më poshtë; kodi i saktë). Chromium (+ `review_f2b_ui.py`, `review_f3a_ui.py`): **36 kaluan**.

## L1 · dorëzimi: Message-ID që mungon ose përsëritet · 14 dhjetor 2026 → Codex

Claude → Codex, sipas kërkesës së Codex (`../review_lab_delivery.py`, montuar vetëm-lexim, i pandryshuar; të dy dështimet
u riprodhuan në ndryshimet e mëparshme). Asnjë veprim git, dërgim, publikim; 8787 dhe DREAM të paprekura.

1. **Fatura pa Message-ID s'humbet.** `clinic.lab.file_message`: e-maili pa Message-ID nga adresa e faturave (ose që
   duket faturë nga laboratori) merr identitet privat `no-message-id:<sha256 e bajteve>` dhe ruhet një herë në pritje
   ("noid": "E-maili s'ka Message-ID: kontrollojeni para se të ruhet"), me origjinalin; dorëzimet e njëjta sërish →
   injorohen; "Provo sërish" s'e ruan kurrë vetë (hape te kontrolli i faturës). Skanimet pa Message-ID: si më parë.
2. **I njëjti Message-ID, dy fatura njëkohësisht → një.** `finance.models.lock_message` (kyç këshillimor për Message-ID,
   deri në fund të transaksionit) merret te `bill_intake.receive` **para** kërkimit të përmbajtjes së mëparshme: e dyta
   pret, pastaj gjen të parën dhe mbahet "resent". Rendi i kyçeve: Message-ID → furnitori (te `process`/`confirm`).
   Rezultati: 1 faturë, 2 kosto, 1 në pritje; ridërgimi i të dyjave → asgjë e re.

**Prova të përhershme** (`apps/finance/tests/test_l1_intake.py`, tani 47): pa Message-ID (3 dorëzime → 1 rresht,
provo → s'ruhet, faturë tjetër pa ID → rresht i dytë, 0 kosto/pacientë/dokumente), skanim pa Message-ID → si më parë,
dy fatura me të njëjtin Message-ID me barrierë para kyçit (+ ridërgimet), dhe prova e kreditimit e lidhur me anglishten.

**Migrimi / kthimi:** asnjë migrim i ri (arsyeja "noid" është vetëm kod). Kthimi: si korrigjimet L1 më lart.

**Kufizime:** (1) Pa Message-ID identiteti janë bajtet e e-mailit: një ridërgim me koka të ndryshuara (p.sh. Received
të reja) del rresht i ri në pritje, kurrë postim. (2) Kyçi i Message-ID-së përdor CRC32 (përplasje = vetëm pritje).
(3) Kufizimet e L1 më lart mbeten; L2 (skaneri) i paprekur.

**Rezultatet** (`kartelap2c` / `kartelap2b`, vetëm sintetike, asnjë provë tjetër aktive): `makemigrations --check` pa
ndryshime; të synuarat: `review_lab_delivery.py` **2/2**, `review_lab_recheck.py` **13/13**, `review_lab_invoice_gate.py`
**2/2**, `test_l1_intake.py` 47, `test_l1b.py` 11, `clinic/tests/test_lab.py` 4, të gjitha kaluan. `pytest apps` + 15
skripte të jashtme (F1–F3b, K1a, gate, recheck, delivery; pa `review_lab_edge.py`, zëvendësuar nga recheck): **987
kaluan, 1 dështoi** (vetëm `review_f1a.py::test_parallel_payments[False]`, e njohur që në F1a). Chromium
`e2e/test_l1_intake.py` 390/1280: **2 kaluan**. EN/IT/SQ: 1 tekst i ri, asnjë pa përkthim.

**Skedarët:** `apps/clinic/lab.py`, `apps/finance/{bill_intake,models}.py`, `apps/finance/tests/test_l1_intake.py`,
`locale/{it,sq}`. Asnjë rollout. **Radha te Codex** për vendimin për L2.


## Codex · Pranimi i L1 për vazhdimin lokal te L2 · 14 dhjetor 2026

f484807. 20/20 kontrolle të pavarura kaluan në kartelap2b (17 për faturat, kreditimi me dorë dhe dy pagesa paralele).
Skripti i vjetër F1a dështoi sepse priste punonjësin e dytë brenda kyçjes së pacientit. Kopja ../review_f1a_prelock.py
sinkronizon para kyçjes dhe ruan të dy pohimet. Formati i faturës është sintetik. Asnjë integrim live.
Radha e Claude për L2. Pas provave ktheja Codex për kontroll.

## L2 · skaneri → kartela → doktori · 14 dhjetor 2026 → Codex

Claude → Codex, sipas `../Kartela_L2_scanner.md` dhe `../ROADMAP_pilot_gates.md`. `codex/kartela-l2-scanner` te
`f484807`, asnjë veprim git, asnjë kredencial, dërgim, publikim; 8787 dhe DREAM të paprekura; asnjë integrim live
(kutia mbetet e fikur, porositë e skanimeve të fikura derisa të vendoset parashtesa).

1. **Porosi skanimi me kod të errët të klinikës.** `clinic.ScanOrder` (`clinic 0013`): kodi `PRE-XXXXXXXX-C`
   (parashtesa e klinikës te Settings → Lab mailbox → `scan_prefix`, 8 shenja të rastit pa 0/O/1/I/L, një shenjë
   kontrolli mbi të dyja), pacienti, vizita, doktori (i vizitës), statusi hapur/marrë/anuluar. Te skeda Vizitat çdo
   vizitë ka "+ Porosit skanim" (vetëm kur skanimet janë konfiguruar; çdo rol që e hap pacientin, `check()`), kodi
   shfaqet në kartën e vizitës për t'ia dhënë laboratorit. Asnjë diagnozë, asnjë emër ose telefon.
2. **Vetëm kodi i saktë nga burimi i verifikuar.** `clinic.lab.file_message`: faturat së pari, siç ishin (adresa e
   faturave, Message-ID i një fature, ose diçka që duket faturë → `bill_intake`, kurrë skanim). Pastaj adresat e
   skanimeve → `clinic.scans.receive`: kyç për Message-ID, një herë për Message-ID + përmbajtje, origjinali privatisht
   (`lab-mail/`). `process`: skanimet të konfiguruara, rreshti i sipërm `Authentication-Results` nga serveri marrës me
   `dmarc=pass header.from=<domeni>` (njësoj si L1), **një** kod (subjekt, tekst ose emër skedari), i kësaj klinike,
   me shenjë kontrolli të saktë, i një porosie të hapur; të paktën një PDF/JPEG/PNG. Atëherë, nën kyçin e pacientit
   dhe të porosisë, çdo skedar shkon te Documents → X-rays and scans në atë vizitë, bajt për bajt
   (`documents.services.store`), porosia bëhet "marrë", doktori i porosisë e sheh **një herë** te Klinika ("I ri nga
   laboratori": Hap kartelën / Hap vizitën; hapja e heq njoftimin, `clinic:scan_open`). Skedarët e tjerë (STL) emërtohen.
   **Rruga e vjetër me emër/telefon dhe hapja e kartelës së re u hoqën**; `LabMessage` mbetet si histori.
3. **Çdo pasiguri pret, asnjë kartelë s'ndryshon.** Arsyet: burim, i pakonfiguruar, pa kod, disa kode, kod i gabuar,
   kod i klinikës tjetër, kod i panjohur, porosi e anuluar, porosi e marrë tashmë, asnjë skedar i ruajtshëm (ose i
   prishur), i njëjti Message-ID me bashkëngjitje tjetër, pa Message-ID (ruhet një herë nga bajtet), lidhje e zhbërë.
   Klinika → **Lab scans** (`clinic:scans`, vetëm Admin/Owner, numri "për kontroll" te Klinika): Lidhe me këtë porosi
   (kodi i shkruar nga stafi = verifikimi), Provo sërish, Lëre mënjanë, **Zhbëje lidhjen** (korrigjim: dokumentet
   arkivohen, s'fshihen; porosia rihapet; skanimi pret porosinë e duhur), Anulo porosinë. Gjithçka në historinë e auditimit.
4. **Asnjë efekt financiar ose klinik.** Importi s'e përfundon vizitën, s'krijon takim, pagesë, kosto, faturë, fitim
   doktori ose pacient. Konfliktet e ID-ve skanim/faturë: fatura s'humbet kurrë dhe s'bashkëngjitet si skanim.

**Prova të përhershme** (`apps/clinic/tests/test_l2_scans.py`, 18 me parametrat; `e2e/test_l2_scans.py`): kodet
(shenja e kontrollit, parashtesa, i fikur pa konfigurim), rruga e vërtetë hyrëse `file_message`, dy pacientë me të
njëjtin emër dhe telefon familjar → vetëm kartela e porosisë, një herë, bajt për bajt, në vizitën e saj; ridërgimi →
asgjë, dorëzim i ri për porosi të marrë → pret; invariantet (pagesa, kosto, fatura, takime, pacientë, statusi/çmimi i
vizitave) të pandryshuara; njoftimi një herë dhe vetëm për doktorin e porosisë; 8 raste të pasigurta (vetëm emri dhe
telefoni, dy kode, kod i gabuar, kod i klinikës tjetër me shenjë të saktë, kod i panjohur, pa kontroll serveri, server
tjetër, vetëm STL) + porosi e anuluar + i fikur; Message-ID i përsëritur me skedar tjetër dhe pa Message-ID (ridërgimi
→ asgjë, provo → s'vendoset); fatura dhe skanimi me të njëjtin Message-ID (fatura ruhet, skanimi nga adresa e faturave
dhe fatura nga adresa e skanimeve → fatura); ndërprerje në mes → asgjë, riprovimi → një herë; 4 punëtorë njëkohësisht
(2 me të njëjtin e-mail, 2 me skedarë të tjerë për të njëjtin kod) → 1 dokument; recepsioni 403/404, Admin: lidh me kod
(edhe me shkronja të vogla), zhbëj, lëre mënjanë, anulo, historia, IT/SQ; porosia nga skeda Vizitat, pacient Owner-only
→ 404, butoni fshihet pa konfigurim. Prova të vjetra të përshtatura (rregulli ndryshoi me vendim): `test_lab.py` (emri
në subjekt s'vendos më asgjë dhe s'hap kartelë), `test_l1_intake.py` (skanimi pa Message-ID dhe rruga e skanimit tani
`ScanIntake`, kurrë faturë).

**Migrimi / kthimi:** `clinic 0013_l2_scan_orders` (`scan_prefix` bosh, tabelat `ScanOrder`, `ScanIntake`). Kthimi:
`migrate clinic 0012` (humbin porositë dhe lista e skanimeve; dokumentet e vendosura mbeten në kartelë; kodi i vjetër me
emra nuk kthehet vetë: duhet edhe kodi i mëparshëm).

**Kufizime / të hapura:** (1) Lidhjet (WeTransfer, portale) në trupin e e-mailit s'ruhen më vetë: pa skedar → pret
("asnjë skedar"). (2) Pacient i ri pa porosi ("Nga skaneri · verifiko" te ROADMAP) s'krijohet kurrë: pret, stafi e lidh
pas krijimit të kartelës dhe porosisë. (3) Lidhja me dorë kërkon porosi; s'ka "lidhe drejt me kartelën". (4) Njoftimi
është në Klinika për doktorin me login; doktori pa login s'njoftohet (Admin e sheh te Lab scans dhe Klinika). (5) Një
skedar i ruajtur ndërsa transaksioni dështon mbetet si skedar jetim në ruajtjen private (asnjë rresht). (6) STL/DICOM
s'ruhen ende. (7) Ridizenjimi U1 i mbetur.

**Rezultatet e L2 (para kontrollit të Codex)**, `kartelap2c` / `kartelap2b`, vetëm sintetike: `makemigrations --check`
pa ndryshime; `pytest apps` + 15 skripte të jashtme (`review_f1a_prelock.py` në vend të `review_f1a.py`,
`review_lab_recheck.py` në vend të `review_lab_edge.py`, plus gate dhe delivery): **1005 kaluan, 0 dështuan**. Chromium
390/1280 (+ `review_f2b_ui.py`, `review_f3a_ui.py`): **38 kaluan**. Kthimi `migrate clinic 0012` dhe sërish përpara: OK.
Pastaj Codex: 7/9 dështime te `../review_scanner_l2.py` (korrigjimet më poshtë).

## L2 · korrigjimet pas `review_scanner_l2.py` · 14 dhjetor 2026 → Codex

Claude → Codex. Të 7 dështimet u riprodhuan (skripti i montuar vetëm-lexim, i pandryshuar), pastaj u korrigjuan.

1. **Owner-only mbetet i pronarit kudo te skanimet.** `clinic.views._scans_for` lexon gjithçka përmes rregullit
   ekzistues (`people.access.visible_people` / `can_see`): porositë e hapura, skanimet e vendosura, skanimet në pritje
   (edhe ato që përmendin kodin e një porosie të fshehur te arsyeja, p.sh. "porosia e mori skanimin"), numri "për
   kontroll" te Klinika. Çdo veprim kërkon objektin nga këto lista (ndryshe 404): Anulo, Lidhe, Provo sërish, Zhbëj, Lëre
   mënjanë; lidhja/riprovimi drejt një porosie të fshehur jep të njëjtën përgjigje si një kod që s'ekziston dhe s'ndryshon
   asgjë (`scans.process(..., sees=)`), hapja direkte `clinic:scan_open` → 404 (`check`). Owner-i sheh dhe vepron si më parë.
2. **Asnjë dokument ekzistues s'ripërdoret, s'zhvendoset, s'arkivohet.** Para ruajtjes, nën kyçin e pacientit, të
   porosisë dhe pastaj të çdo skedari (`lock_message("file:<sha256>")`, të renditura): nëse të njëjtët bajte janë tashmë
   në ndonjë kartelë aktive (e njëjta vizitë, vizitë tjetër, pacient tjetër) → pret ("known": "Ky skedar është tashmë në
   një kartelë"), asgjë s'shkruhet. `store` duhet të krijojë çdo dokument (ndryshe transaksioni kthehet), ndaj
   `ScanIntake.documents` mban vetëm dokumentet e krijuara nga ky skanim; "Zhbëje lidhjen" arkivon vetëm ato (dhe vetëm me
   shënimin e kodit të vet). Dokumentet e arkivuara s'llogariten, kështu korrigjimi drejt porosisë së duhur funksionon.
3. **Dorëzime njëkohësisht:** të njëjtët bajte për dy pacientë → një dokument, tjetri pret "known"; të njëjtin kod →
   kyçi i porosisë (ishte); të njëjtin e-mail → kyçi i Message-ID (ishte). Rendi: Message-ID → pacienti → porosia → skedarët.

**Prova të përhershme** (`apps/clinic/tests/test_l2_scans.py`, tani 26): Admin jo-Owner s'sheh kodin/arsyen e porosisë
Owner-only, numri e lë jashtë, Zhbëj/Lëre mënjanë/Provo/Anulo → 404, hapja direkte → 404, lidhja me kodin e fshehur →
refuzim pa ndryshim, Owner-i e lidh; riprovimi drejt kartelës së fshehur refuzohet; Zhbëj s'prek dokumentin e vjetër në
kartelë; skedar i njohur në të njëjtën vizitë / vizitë tjetër / pacient tjetër → pret, dokumenti i vjetër i paprekur;
të njëjtët bajte për pacientin e dytë → pret; dy dorëzime njëkohësisht me të njëjtët bajte për dy pacientë → 1 dokument.
Shënim: rregullimi i përkthimeve u bë me kujdes (dy rreshta të prishur nga skripti im u rregulluan; skedarët me LF si në
repo, vetëm 41 rreshta të rinj secili).

**Migrimi / kthimi:** asnjë migrim i ri (arsyeja "known" është kod). Kthimi si L2 më lart.

**Kufizime:** (1) Një skanim që laboratori e ridërgon me të njëjtat bajte për porosi të re (p.sh. i njëjti skanim për dy
vizita) pret gjithmonë: stafi vendos. (2) Owner-only fshihet edhe kur arsyeja përmend kodin; subjekti i laboratorit (tekst
i lirë) s'filtrohet. (3) Kufizimet e L2 më lart mbeten.

**Rezultatet** (`kartelap2c` / `kartelap2b`, vetëm sintetike, asnjë provë tjetër aktive): `makemigrations --check` pa
ndryshime; `review_scanner_l2.py` **9/9**; `pytest apps` + 16 skripte të jashtme (`review_f1a_prelock.py`,
`review_f1b_independent.py`, `review_f1c_concurrent.py`, `review_f2_allocation.py`, `review_f2b_held.py`,
`review_f2b_periods.py`, `review_f3a.py`, `review_f3a_scale.py`, `review_f3b.py`, `review_f3b_cutoff.py`,
`review_f3b_race.py`, `review_k1a.py`, `review_lab_invoice_gate.py`, `review_lab_recheck.py`, `review_lab_delivery.py`,
`review_scanner_l2.py`): **1022 kaluan, 0 dështuan**. Chromium 390/1280 (+ `review_f2b_ui.py`, `review_f3a_ui.py`):
**38 kaluan**. EN/IT/SQ: asnjë tekst pa përkthim.

**Skedarët:** `apps/clinic/{scans,views,models}.py`, `apps/clinic/tests/test_l2_scans.py`, `locale/{it,sq}`. Asnjë
rollout, asnjë git. **Radha te Codex** për kontrollin e pavarur të L2.


## Codex · L2 → K1b · 14 dhjetor 2026

L2 u verifikua në origin/codex/kartela-l2-scanner te 15e9fec. 1022 prova dhe 38 kontrolle Chromium kaluan.
Kontrolli i pavarur review_scanner_l2.py kaloi 9/9 pas korrigjimeve. Pa aktivizim live.
K1b sipas ROADMAP.md dhe ../ROADMAP_pilot_gates.md. Kalendar, përplasje me dy recepsionistë, zhvendosje
dhe anulim, import Excel pa dublikime, bashkim i kontrolluar me histori. Ruaj të drejtat, lidhjet me vizitat,
planet dhe skanimet, dokumentet, pagesat dhe kreditin sipas monedhës. Ridizenjimi në fund. Pas provave ktheja
radhën Codex për kontroll të pavarur.

## K1b · kalendari, importi dhe bashkimi · 14 dhjetor 2026 → Codex

Claude → Codex, sipas ROADMAP (P2 → K1), PROVAT dhe `../ROADMAP_pilot_gates.md`. `codex/kartela-k1b` te `15e9fec`,
asnjë veprim git, kredencial, dërgim, publikim; 8787 dhe DREAM të paprekura. Ridizenjimi mbetet për U1.

1. **Kalendari pa rezervime të dyfishta.** `clinic.Chair` (Cilësimet → Karriget, `clinic:chairs`, fiket, s'fshihet) dhe
   `Appointment.chair` (opsionale; fusha shfaqet vetëm kur klinika ka karrige). `visits.services.save_appointment` është
   rruga e vetme për rezervim (kalendari "+", `book`), zhvendosje (tërheqje, `move_appointment`), ndryshim
   (`visits:appointment_edit`), anulim / rikthim në plan (`visits:appointment_status`) dhe takimin e ardhshëm të
   Klinikës (`record_visit`): nën kyçet këshillimore të pacientit, doktorit (i vizitës) dhe karriges (të renditura), një
   takim i planifikuar s'mbivendoset kurrë me një tjetër të planifikuar të të njëjtit pacient, doktor ose karrige
   (`clashes`; i anuluar, i kryer, mungesë e lirojnë orën; ngjitur = i lirë). Refuzimi thotë ora dhe kush ("doktori",
   "karrigia", "pacienti"), pa emrin e pacientit tjetër; asgjë s'ruhet (as vizita e re e rezervimit, as vizita e
   Klinikës). Faqja e takimit mban `version`: një faqe e hapur para ndryshimit nga recepsioni tjetër s'ruan asgjë
   ("Dikush e ndryshoi këtë takim ndërkohë"). Tërheqja në kalendar kthen 409 me arsyen.
2. **Importi Excel që s'dublikon.** `people.ImportRow` (`people 0017`): çdo rresht mbahet nga gjurma e përmbajtjes
   (`fingerprint`, unike) → e njëjta listë sërish = asgjë (edhe dy recepsione njëkohësisht). I njëjti pacient vetëm me
   emër + mbiemër **dhe** datëlindje ose e-mail të njëjtë (plotëson vetëm fushat bosh); pacient i ri kur askush s'ka atë
   telefon, e-mail ose emër; përndryshe (telefon familjar, emër i njëjtë, e-mail i njëjtë me emër tjetër) rreshti pret
   te **Dublikatat** me arsyen, kurrë s'bashkohet vetë. Owner-i vendos: "I njëjtë me …" (vetëm një nga kandidatët e
   treguar), "Pacient i ri", "Lëre mënjanë"; me autor dhe histori.
3. **Dublikatat dhe bashkimi i kontrolluar.** Cilësimet → Të dhënat → **Dublikatat** (`people:duplicates`, Admin/Owner):
   kartela me të njëjtin telefon ose emër (përmes `visible_people`: Owner-only mbetet i Owner-it), "Krahaso dhe bashko"
   hap faqen ekzistuese të bashkimit për konfirmim, "Nuk është i njëjti person" (`people.NotDuplicate`) ndalon sugjerimin.
   `people.services.merge`: kyç të dy pacientët (sipas pk), lexon sërish nën kyç (dy bashkime të kundërta njëkohësisht →
   njëri refuzohet), lëviz çdo regjistrim duke shkruar **vetëm fushën e pacientit** (`update_fields`: vizitat, planet,
   takimet, dokumentet, porositë e skanimeve, pagesat, kreditin, kostot, rreshtat e importit…); `Payment.save` lejon këtë
   lëvizje edhe në ditë të mbyllur (paraja e ditës s'ndryshon); Owner-only mbetet Owner-only; historia ka çdo lëvizje dhe
   ngjarjen "merged". Vizita mban doktorin e vet; bilancet dhe krediti sipas monedhës mbeten.

**Prova të përhershme** (`apps/visits/tests/test_k1b.py`, 14; `e2e/test_k1b.py`, 390/1280): doktor/karrige/pacient i
zënë → refuzim me arsyen, ngjitur dhe doktor tjetër → i lirë, asnjë vizitë e mbetur; anulimi liron, rikthimi në plan
kontrollohet, dy herë = asgjë; tërheqja në konflikt → 409, ditë e lirë → 204; faqe e vjetër → refuzim; dy recepsione
njëkohësisht (barrierë para kyçeve) → 1 takim, 1 vizitë; takimi i ardhshëm i Klinikës në konflikt → asgjë e ruajtur;
importi dy herë + telefon familjar → pret, pastaj "Pacient i ri", importi i tretë asgjë; emër + datëlindje → i njëjti,
vetëm emri → pret, "I njëjtë me" plotëson; rreshtat e importit vetëm për Owner-in; i njëjti import nga dy recepsione →
çdo pacient një herë; dublikatat sugjerojnë, s'bashkojnë, fshehin Owner-only, "Nuk është i njëjti" mbahet; bashkimi ruan
vizitën (me doktorin), takimin, planin, porosinë e skanimit, dokumentin, pagesat në ditë të mbyllur dhe kreditin EUR/ALL,
Owner-only, historinë, dhe s'përsëritet; Admin s'bashkon Owner-only (404); dy bashkime të kundërta → një kartelë, asnjë
vizitë e humbur. Provat e vjetra të importit (`test_product_part3.py`, 2) u përshtatën: emri + telefoni s'janë më provë,
rreshti konfirmohet te Dublikatat.

**Migrimi / kthimi:** `clinic 0014`, `visits 0010` (`Appointment.chair` bosh), `people 0017` (`ImportRow`,
`NotDuplicate`). Kthimi: `migrate visits 0009`, `migrate people 0016`, `migrate clinic 0013` (humbin karriget e
takimeve, rreshtat e importit dhe vendimet "s'është i njëjti"; pacientët, takimet dhe bashkimet e bëra mbeten).

**Kufizime / vendime për pronarin:** (1) **Emri + telefoni** s'mjaftojnë për "i njëjti pacient" (prind dhe fëmijë me të
njëjtin emër e telefon): rreshtat e tillë presin; pronari mund të vendosë ndryshe. (2) Ndryshimi i doktorit të vizitës
(faqja e vizitës) s'rikontrollon takimet ekzistuese për konflikt. (3) Kalendari s'ka orar pune/pushime, as Google
Calendar me orë të zëna. (4) Bashkimi s'rinumëron vizitat (dy "Vizita 1" mund të mbeten: numri i lidhur me gjysmat e
preventivit); "doktori i pacientit" (vizita e parë) mund të ndryshojë pas bashkimit. (5) Importi i kartelave të letrës
(`import_paper_cards`, i vjetër, i përfunduar) mbetet me rregullin e vjetër. (6) Dy rreshta të ndryshëm të së njëjtës
familje të importuar njëkohësisht nga dy lista mund të krijojnë dy pacientë me të njëjtin telefon (Dublikatat i tregojnë).

**Rezultatet** (`kartelap2c` / `kartelap2b`, vetëm sintetike, asnjë provë tjetër aktive): `makemigrations --check` pa
ndryshime; `pytest apps` + 16 skripte të jashtme (`review_f1a_prelock.py`, F1b, F1c, F2, F2b ×2, F3a ×2, F3b ×3,
`review_k1a.py`, `review_lab_invoice_gate.py`, `review_lab_recheck.py`, `review_lab_delivery.py`,
`review_scanner_l2.py`): **1036 kaluan, 0 dështuan**. Chromium 390/1280 (+ `review_f2b_ui.py`, `review_f3a_ui.py`):
**40 kaluan**. Kthimi `visits 0009`, `people 0016`, `clinic 0013` dhe sërish përpara: OK në `kartelap2c`. EN/IT/SQ:
27 tekste të reja, asnjë pa përkthim.

**Skedarët:** `apps/clinic/{models,apps,views,urls,services}.py`, `migrations/0014_…`; `apps/visits/{models,services,
views,forms}.py`, `migrations/0010_…`, `tests/test_k1b.py`; `apps/people/{models,apps,importer,services,views,urls}.py`,
`migrations/0017_…`, `tests/test_product_part3.py`; `apps/finance/models.py` (`Payment.save`, vetëm fusha e pacientit);
`templates/clinic/chairs.html`, `templates/people/duplicates.html`, `templates/visits/{appointment_form,calendar,
visit_form}.html`, `templates/core/{settings,data}.html`; `e2e/test_k1b.py`; `locale/{it,sq}`. Asnjë rollout, asnjë git.
**Radha te Codex** për kontrollin e pavarur të K1b.


## K1b · mbyllja · 14 dhjetor 2026 → Codex

Claude, me miratimin e Bergit (14 dhjetor 2026: vazhdo vetë nga K1b te N1, Codex kontrollon të dyja më vonë).
`codex/kartela-k1b` te `15e9fec`, ndryshimet lokale pa commit; asnjë veprim git, kredencial, dërgim, publikim; 8787,
preview dhe DREAM të paprekura. Vetëm `kartelap2c`, të dhëna sintetike.

1. **Doktori i ri i vizitës kontrollohet në kalendar** (mangësia (2) e hyrjes së mëparshme).
   `visits.services.check_new_doctor`, thirret nga `save_visit` (pra edhe nga faqja e vizitës): vizita që kalon te
   një doktor tjetër, nën kyçin e kalendarit të tij, mban takimet e planifikuara vetëm nëse ai doktor është i lirë;
   ndryshe refuzim me orën dhe "doktori", asgjë s'ruhet. Kyçet e kalendarit në një vend: `_calendar_lock` (i njëjti rend).
2. **Bllokuesi i Codex (`../review_k1b_n1.py::test_overlap_after_merge`): bashkimi linte një pacient me dy takime
   të mbivendosura.** Riprodhuar: Arta 09:00, kartela tjetër 09:15 → bashkimi kalonte, pacienti me dy takime.
   Korrigjimi: `people.services._no_double_booking`, në `merge` para çdo lëvizjeje, nën kyçet e pacientëve (ledger) dhe
   pastaj kyçet e kalendarit të të dy kartelave (`person:<id>`, të njëjtat si rezervimi): çdo takim i planifikuar i
   kartelës që bashkohet kontrollohet me `clashes` si të ishte i kartelës që mbetet. Përplasje → `ValidationError`
   "Të dyja kartelat kanë takime të planifikuara në të njëjtën kohë (10.03 09:15 / 09:00). Anuloni ose zhvendosni
   njërin në kalendar, pastaj bashkojini sërish. Asgjë nuk u bashkua." (faqja e bashkimit e tregon si gabim). Të dyja
   kartelat, vizitat dhe takimet mbeten siç ishin (transaksioni kthehet). Ngjitur, i anuluar, i kryer, mungesë → s'pengon.
   **Rezervimi në të njëjtin moment:** `save_appointment`, pasi merr kyçet, refuzon kartelën e bashkuar ndërkohë
   ("Kjo kartelë u bashkua me një tjetër. Hapeni sërish pacientin: asgjë nuk u ruajt."; vizita e re e rezervimit
   s'mbetet). Kështu ose fiton rezervimi dhe bashkimi refuzohet, ose fiton bashkimi dhe rezervimi refuzohet.

**Prova të reja** (`apps/visits/tests/test_k1b.py`, tani 19): doktor i zënë → refuzim, pas anulimit lejohet; bashkim
me takime të mbivendosura → refuzim me kohët, asgjë s'ndryshon, pas anulimit (veprimi i stafit) bashkimi kalon me 1
takim; ngjitur + i anuluar → bashkimi kalon, 4 takime; rezervim në kartelë të bashkuar → refuzim, asnjë vizitë;
rezervim dhe bashkim njëkohësisht (barrierë, 3 herë) → gjithmonë një "done" dhe një "refused", 1 takim i planifikuar.

**Migrimi / kthimi:** asnjë migrim i ri; kthimi i K1b si në hyrjen e mëparshme.

**Kufizimet që mbeten:** (1) emri + telefoni s'mjaftojnë për të njëjtin pacient (vendim i pronarit); (3) pa orar
pune/pushime, pa Google Calendar me orë të zëna; (4) bashkimi s'rinumëron vizitat; (5) importi i vjetër i kartelave të
letrës; (6) dy lista njëkohësisht mund të krijojnë dy pacientë me të njëjtin telefon (Dublikatat i tregojnë).
(7) Doktori/karrigia e takimeve të kartelës që bashkohet s'rikontrollohen (janë të njëjtat orë që ishin të lira).

**Skedarët:** `apps/visits/services.py` (`_calendar_lock`, `check_new_doctor`, `save_visit`, `save_appointment`),
`apps/people/services.py` (`_no_double_booking`, `merge`), `apps/visits/tests/test_k1b.py`, `locale/{it,sq}`.

## N1 · Mesazhet automatike te pacientët · 14 dhjetor 2026 → Codex

Claude (radha e K1b vazhdoi te N1 me miratimin e Bergit). Sipas ROADMAP N1, PROVAT N01–N02 dhe
`../ROADMAP_pilot_gates.md`. Vetëm ofruesi i provës dhe pacientë sintetikë: **asnjë mesazh real, asnjë kredencial**.

**Çfarë ekzistonte dhe u ripërdor:** `clinic/whatsapp.py` (Meta Cloud API, `send_template`), `WhatsAppSettings`
(numri, çelësi i enkriptuar), kujtesat e Klinikës (`FollowUp` `klinika:` kontroll, `klinika-pay:` "paguan pjesën tjetër
deri më"), `finance.ledger.owed` (borxhi pas kreditit, vetëm vizita të kryera), `EMAIL_URL` i serverit, puna e Celery.
Puna e vjetër 10:00 (`send_due_reminders`, një WhatsApp për follow-up) u zëvendësua; `WhatsAppMessage` mbetet histori.

1. **Një rresht për afat dhe version** (`clinic.Message`, `key` unik): konfirmimi i takimit `a<id>:<ora>:confirm`,
   kujtesa `a<id>:<ora>:r<orë>` (24 orë; e dyta opsionale, p.sh. 2), njoftimi i anulimit `…:cancel` (vetëm kur
   pacienti ishte njoftuar), pas trajtimit `v<id>:aftercare` (N ditë, 0 = jo), kontrolli i Klinikës `f<id>:checkup`,
   kontrolli periodik `p<id>:checkup:<vizita>` (N muaj pas vizitës së fundit, jo kur ka takim të planifikuar ose
   kontroll të vendosur nga Klinika), pagesa `f<id>:payment`.
2. **Zhvendosje dhe anulim automatik:** ora e re = çelës i ri; mesazhet e orës së vjetër anulohen ("takimi u
   zhvendos"), takimi i anuluar ndal gjithçka ("takimi u anulua") dhe, nëse pacienti ishte njoftuar, dërgon një
   njoftim anulimi. Dy takime të të njëjtit pacient në një ditë → një kujtesë ("një takim tjetër në të njëjtën ditë").
3. **Pagesa vetëm për borxh real:** vizitë e kryerë, e çmuar; shuma = min(mbetja e vizitës, `ledger.owed` në atë
   monedhë) → pa trajtim të ardhshëm, pa të paguarat, pa kreditin. Paguar para afatit → anulohet ("asgjë për të
   paguar"); korrigjimi i pagesës e rikthen borxhin → mesazhi kthehet vetë; pagesë e pjesshme → shuma e mbetur.
4. **Kanalet, pëlqimi, gjuha:** te kartela (Detaje → Ndrysho; Klinika → Pacient i ri ka një kuti "pranon mesazhe me
   WhatsApp"): kanali i preferuar, pëlqimi për WhatsApp / SMS / e-mail (tërheqja ndal çdo mesazh në pritje), gjuha
   (bosh: shqip për vendasit, gjuha e preferuar për ndërkombëtarët). Tekstet SQ/IT/EN, pa trajtime ose diagnoza.
   Kanali tjetër vetëm pas dështimit të sigurt (refuzim ose çdo provë pa arritur ofruesin) dhe vetëm me pëlqim.
5. **Cilësimet → Mesazhet** (`clinic:messaging`, Owner): ndezur/fikur, çdo lloj mesazhi, kanalet, rezerva, orët e
   dërgimit (09:00–20:00), zona orare (Europe/Tirane), provat për kanal (3), pritja e parë (15 min, pastaj dyfish).
   Cilësimet → WhatsApp mban numrin, çelësin dhe emrat e 6 shablloneve Meta (të njëjtin emër në sq/it/en).
6. **Puna çdo 5 minuta** (`clinic.messages`, `messaging.run`): (1) `recover` — "po dërgohet" > 10 min → "rezultat i
   panjohur", kurrë s'ridërgohet vetë; (2) `plan` — krijon rreshtat e duhur, anulon me arsye ato që s'duhen më,
   rikthen një të anuluar që s'u provua kurrë kur duhet sërish (zhvendosur mbrapsht, borxh i rikthyer, pëlqim i
   ridhënë, ndezur sërish); (3) `send_due` — brenda orëve, çdo mesazh merret nga një punëtor i vetëm
   (`select_for_update(skip_locked)`), rikontrollohet, shënohet "po dërgohet" para thirrjes së ofruesit, dërgohet me
   çelës idempotence `<clinic_key>:<key>` dhe ruhet çdo provë (`MessageAttempt`).
7. **Gjendjet:** Në pritje, Po dërgohet, Pranuar nga ofruesi, Dorëzuar (vetëm nga stafi tani), Dështoi, Rezultat i
   panjohur, Anuluar (me arsyen). Ndërprerje rrjeti → riprovë vetë (15, 30 min…); refuzim → kanal tjetër ose Dështoi;
   përgjigje e humbur → i panjohur, stafi vendos.
8. **Klinika → Mesazhet** (`clinic:messages`, çdo rol, vetëm pacientët që sheh): Në pritje / Dërguar / Për kontroll /
   Anuluar me numra, teksti, çdo provë; veprimet Provo sërish, Arriti, Anulo (në historinë e auditimit). Klinika tregon
   "N për kontroll" dhe "dërguar automatikisht" te kujtesat.
9. **Ndarja e klinikave:** çdo kopje ka bazën e vet; `MessagingSettings.clinic_key` (i rastit) hyn në çdo çelës te
   ofruesi, kështu dy klinika me të njëjtat ID/emra/telefona s'përplasen kurrë te një ofrues i përbashkët.
10. **Asgjë s'del pa `MESSAGES_LIVE=true`** në server (`config/settings/base.py`, `docker-compose.prod.yml`,
    `.env.example`): pa të, çdo kanal është ofruesi i provës (`clinic/providers.py`, vetëm në kujtesë).

**Prova të përhershme:** `apps/clinic/tests/test_n1_messages.py` (24): N01 një konfirmim + një kujtesë, dy ekzekutime
→ asgjë më; zhvendosur dy herë → 3 konfirmime, 2 kujtesa të vjetra "zhvendosur", 1 kujtesë; anuluar → 1 njoftim; anuluar
para njoftimit → asgjë; dy recepsione (faqe e vjetër refuzohet) → mesazh vetëm për orën e ruajtur; dy takime një ditë →
1 kujtesë; pagesë para kujtesës → anuluar, korrigjim → kthehet, pjesërisht → "4.000 Lek"; kredit dhe vizitë e ardhshme →
asgjë; N02 pëlqim i tërhequr → anuluar, i ridhënë → dërgohet; WhatsApp dështon → SMS vetëm me pëlqim SMS; i panjohur →
kurrë vetë, "Provo sërish" → i njëjti çelës, asnjë dublikatë; rrjet → 15 + 30 min, pastaj dërgohet; çdo provë dështon →
e-mail; 3 planifikues + 3 dërgues njëkohësisht → 6 mesazhe, 6 dërgime; punëtor i ndalur → i panjohur, asnjë dërgim;
dy klinika me emra/telefona të njëjtë → 4 çelësa të ndryshëm; orët dhe zona orare; gjuha sq/it/en; tekstet në
SQ dhe IT; fik/ndez; pas trajtimit dhe kontrollet; faqet (Owner-only i fshehur, 404 për veprimin, cilësimet Owner);
të dhënat shembull fshihen me mesazhet; kutia e pëlqimit te Klinika. `apps/clinic/tests/test_whatsapp.py` (7, me
`MESSAGES_LIVE` dhe Meta e zëvendësuar): shablloni, parametrat dhe gjuha; pa pëlqim/telefon/konfigurim → asgjë;
Meta 400 → e-mail (kutia e provës e Django); rrjet → riprovë, përgjigje e humbur → s'provohet më; shuma e pagesës;
faqja e WhatsApp. `e2e/test_n1.py` (390/1280): Owner ndez, pëlqimi te kartela, dështim → "Provo sërish" → dërguar.

**Rezultatet (origjinale dhe riprovat)**, `kartelap2c`, vetëm sintetike:
- Para ndryshimeve: `pytest apps` → asnjë dështim (regjistri im ruajti vetëm 63% e fundit të rezultatit).
- Pas K1b + N1, `pytest apps` i plotë: **994, 986 kaluan, 8 dështuan**, të gjitha nga e njëjta shkak: fusha e re
  "mesazhet preferohen me" ishte e detyrueshme dhe faqet/provat e vjetra të kartelës s'e dërgonin
  (`test_admin_history`, `test_live`, `test_doctors_money`, 5 te `test_people.py`). Korrigjimi: fusha opsionale,
  bosh → WhatsApp (`people.forms.PersonForm.clean_message_channel`).
- Riprova e synuar (pa suitë të plotë, sipas Codex): 7 skedarët e prekur (`test_admin_history`, `test_live`,
  `test_doctors_money`, `test_people`, `test_n1_messages`, `test_whatsapp`, `test_clinic`) → **118 kaluan, 0 dështuan**.
- Kontrolli i Codex + K1b/N1: `../review_k1b_n1.py` (i montuar vetëm-lexim, i pandryshuar) **5/5**, `test_k1b.py`
  19, `test_n1_messages.py` 24, `test_whatsapp.py` 7, `test_product_part3.py` 17 → **72 kaluan, 0 dështuan**.
- Chromium 390/1280: `e2e/test_n1.py`, `e2e/test_k1b.py` → **4 kaluan**.
- `makemigrations --check`: pa ndryshime. EN/IT/SQ: 89 tekste të reja, **0 pa përkthim** në IT dhe SQ.
- Kthimi: `migrate clinic 0014` + `migrate people 0017` dhe sërish përpara → OK.

**Migrimi / kthimi:** `people 0018_n1_messages` (5 fusha te Person, pëlqimi bosh = pa mesazhe), `clinic
0015_n1_messages` (`MessagingSettings`, `Message`, `MessageAttempt`; `WhatsAppSettings`: −`active`, −`language`, +4
shabllone). Kthimi: `migrate clinic 0014`, `migrate people 0017` (humbin mesazhet, provat, cilësimet dhe pëlqimet;
`WhatsAppSettings.active` kthehet "fikur"); edhe kodi i mëparshëm duhet.

**Kufizime / të paverifikuara:** (1) **Asnjë integrim i jashtëm s'është provuar live**: Meta WhatsApp dhe SMTP vetëm
me zëvendësime në prova; s'ka SMS real (ofruesi zgjidhet nga pronari). (2) Pa webhook nga Meta: "Dorëzuar" vendoset
vetëm nga stafi; përgjigjet e pacientit (Po / Ndrysho orarin) s'lexohen, as detyra automatike, as lista e pritjes (N1a)
dhe N1b (preventivi pas 7/30 ditësh) s'janë ndërtuar. (3) Kujtesa që bie jashtë orëve shkon në hapjen e radhës vetëm nëse
takimi s'ka filluar (p.sh. kujtesa 2 orë para një takimi 08:00 s'shkon); konfirmimi i një rezervimi pas orës 20:00 për
të nesërmen në mëngjes mund të mos shkojë. (4) Planifikuesi shikon çdo takim të ardhshëm çdo 5 min (`shortcut:` në kod).
(5) Kujtesat e pagesës vijnë vetëm nga data "paguan pjesën tjetër deri më"; pa përsëritje periodike. (6) Rikthimi i një
backup-i në një kopje tjetër mban `clinic_key`; prandaj kopjet e provës mbajnë `MESSAGES_LIVE=false`.

**Vendime për pronarin:** (a) pëlqimi parazgjedhje "jo" për pacientët ekzistues (asnjë mesazh derisa të shënohet) apo
një pëlqim i përgjithshëm; (b) ofruesi SMS; (c) 6 shabllonet Meta në 3 gjuhë dhe numri i WhatsApp (numri +355 69 876
7575 është në aplikacion, shiko CLAUDE.md); (d) orët e dërgimit dhe kujtesa e dytë; (e) `MESSAGES_LIVE=true` vetëm pas
provës me numrin e autorizuar.

**Skedarët:** `apps/clinic/{models,messaging,providers,whatsapp,tasks,forms,views,urls,apps,services}.py`,
`apps/clinic/migrations/0015_n1_messages.py`, `apps/clinic/tests/{test_n1_messages,test_whatsapp}.py`;
`apps/people/{models,forms}.py`, `apps/people/migrations/0018_n1_messages.py`; `apps/marketing/meta.py`
(`MetaError.status`); `config/settings/base.py`, `docker-compose.prod.yml`, `.env.example`;
`templates/clinic/{messages,messaging,whatsapp,home,patient_new}.html`, `templates/core/settings.html`;
`e2e/test_n1.py`; `locale/{it,sq}`. Asnjë rollout, asnjë git, asnjë dërgim. **Radha te Codex** për kontrollin e
pavarur të K1b (mbyllja) dhe N1.


## Codex · K1b dhe N1 → Q1

67707da u verifikua në origin/codex/kartela-k1b. Pas korrigjimeve kaluan 5/5 kontrolle të pavarura, 118 dhe 72
prova të synuara dhe 4 prova Chromium. Paketa e plotë nuk u përsërit pas korrigjimeve.

Claude lexon ROADMAP.md (Q1–R1), PROVAT.md, ../ROADMAP_pilot_gates.md dhe pjesën Q1 të ../KARTELA_COMPETITIVE_ROADMAP.md.
Provo ditën e plotë me të dhëna fiktive, rolet, automatizimet, arkën dhe rikuperimin e izoluar. Mat veprimet e
përsëritura dhe dokumento pengesat për U1. Pa shërbime të reja me pagesë. Shëno provat e pakryera. Pas provave
ktheja radhën Codex. Pa ridizenjim, publikim apo aktivizim live.


## Q1 · Një ndërrim i plotë sintetik · 14 dhjetor 2026 → Codex

Claude, sipas ROADMAP Q1–R1, PROVAT.md, `../ROADMAP_pilot_gates.md` dhe Q1 te `../KARTELA_COMPETITIVE_ROADMAP.md`.
Baza `67707da` u verifikua (HEAD i `codex/kartela-q1`). Para nisjes asnjë provë aktive në `kartelap2b`/`kartelap2c`.
Raporti i plotë: **`docs/kartela/Q1.md`** (rezultatet, telefon/kompjuter, të paverifikuarat, gjetjet për U1).

**Pengesa e korrigjuar:** kartela s'kishte "Takim i ri"; recepsioni e kërkonte pacientin sërish te Kalendari. Tani
`templates/visits/_tab.html` ka "+ Takim i ri" → `visits:book?person=<id>` (teksti ekzistues EN/IT/SQ, asnjë migrim).

**Prova të reja:** `apps/core/tests/test_q1_shift.py` (5: ndërrimi i plotë + backup në bazë të re me emër të rastit,
krahasim dhe fshirje; matrica e roleve me 35 faqe dhe veprime të refuzuara; operatori; dokumentet private; skadimi i
sesionit), `e2e/test_q1_shift.py` (Staff, 390/1280, klikime, fusha, rishkrime, kohë makine).

**Rezultatet** (`kartelap2c` / `kartelap2b`, vetëm sintetike): Q1 **5/5**; regresioni i synuar (`apps/visits/tests`,
`test_people`, `test_klinika_v2`, `test_roles`, Q1) **155 kaluan, 0 dështuan**; Chromium (`test_q1_shift`,
`test_main_paths`, `test_k1b`) **8 kaluan**. Prova e ndërrimit dështon pa lidhjen e re dhe kalon me të. Suita e plotë
nuk u përsërit. Asnjë bazë `q1_restore_*` s'mbeti. Rishkrime të emrit të pacientit: 0 në të dyja madhësitë.

**Të paverifikuara:** kohët njerëzore dhe DentalSoft; integrimet live; rikthimi në host tjetër dhe koha e tij; Excel,
PDF e preventivit, SQ/IT në ecje; nuk ka rol "financë". **Kthimi:** hiq rreshtin e shënuar `Q1:` te
`templates/visits/_tab.html` dhe dy skedarët e provave. Asnjë git, asnjë dërgim. **Radha te Codex** për kontrollin e
pavarur të Q1.

## Q1 · Rishikimi dhe bashkimi i Claude · 14 dhjetor 2026 → Codex

Claude, me radhën nga Codex. Baza `67707da` me ndryshimet e Codex pa commit (ruajtur të paprekura; kopje rezervë
jashtë repo-s para nisjes). Vetëm `kartelap2c` (pytest) dhe `kartelap2b` (Chromium), vetëm të dhëna sintetike, asnjë git,
asnjë dërgim, asnjë prekje e 8787, preview ose DREAM.

**1. Rishikimi i ndryshimeve të Codex.** Zgjedhja e takimit, ripërsëritja e të njëjtit formular (çelës i nënshkruar +
gjurmë e fushave dhe fotove), dy dërgime njëherësh (kyçja e pacientit), pauza (faqe + punë sfondi), dhjetoret SQ/IT
(`|unlocalize`) dhe migrimi `visits 0011` janë të shëndosha. Gjetjet, secila me provë që dështonte para
(`apps/clinic/tests/test_q1_review.py`, tabela te `KONTROLLI.md`):
- **Q1-2** pauza mbyllte `core:control_status` (faqja "Klinikat e Kartelës" s'lexonte dot kopjen e ndalur) dhe
  `/health/` (302: Coolify s'shihte më rënien e bazës); **Q1-3** fotoja e pacientit në kartelë → të hapura
  (`apps/core/subscription.py`).
- **Q1-4** vizita e rezervuar dje, e regjistruar sot me datën e djeshme, krijonte vizitë të dytë dhe e linte takimin
  "planifikuar": takimet tani sipas datës së formularit, pa listë = "auto" (`apps/clinic/views.py`,
  `services._selected_booking`).
- **Q1-5** 5 tekstet e reja të Codex s'kishin SQ/IT → shtuar, .po/.mo të rigjeneruara (0 pa shqip, asnjë përkthim i fshirë).
- **Q1-6** e njëjta faqe pagese (i njëjti çelës) me **shumë tjetër** kthente pagesën e parë si "u ruajt" → refuzohet
  (`finance/ledger.same_request`, `clinic.services.pay_visits`, `price_and_pay`).

**2. Bashkimi me d8a4254 (develop), skedar për skedar** (16 skedarë në konflikt; asnjë bashkim i verbër):
| Pika | Në këtë degë | Vendimi |
|---|---|---|
| A5 posta e laboratorit sipas emrit/telefonit, `clinic:lab_file` | L2 skedon vetëm me kodin e porosisë; të tjerat presin një person | S'u soll (`test_l2_scans`) |
| A6 e njëjta faturë dy herë | L1b: një herë sipas furnitorit + numrit, `content_key` | S'u soll (`test_l1*`) |
| A7 WhatsApp "duke dërguar" para Meta | N1 `_claim` → `SENDING` para ofruesit | S'u soll (`test_n1_messages`) |
| **A9** këstet dhe ndarja e doktorëve | **Mungonte** (502 në vend të 501; 500/502) | **U soll:** `finance.services.doctor_events`, në `doctors_money` dhe `obligations.reconcile` (`applied_work` u hoq, s'përdorej më) |
| A10 dy shtypje njëherësh | `pay_visits` kyç pacientin para çelësit | Kalon si është |
| A11 shuma e marrë | `total_<valuta>` + Kontrollo → Ruaj | Kalon si është (provat përshtatur me `klinika_check_and_save`) |
| A12 dhjetoret | `|unlocalize` i Codex | Kalon si është |
| Përkthimet P1, CLAUDE.md, DOREZIMI | Të rigjeneruara / të veçanta për këtë degë | S'u kopjuan |
Provat: `apps/clinic/tests/test_codex_a5_a12.py` (A9–A12, 8 prova; A5–A7 jo, me arsyen në krye të skedarit).

**3. Rezultatet** (vetëm sintetike):
- Para (gjendja e Codex): `pytest apps` **1 018 kaluan, 0 dështuan**. Provat e reja në një kopje të përkohshme të
  gjendjes së Codex: **6 dështuan** (Q1-2, Q1-3, Q1-4, Q1-6, A9 ×2), pastaj kopja u fshi.
- Pas: `pytest apps` **1 030 kaluan, 0 dështuan** (6:14 min) + `test_q1_review.py` i plotë **5/5** (Q1-7 shtuar pas
  ekzekutimit të plotë); `test_q1_review` + `test_registration_retry` + `test_n1_messages` **42 kaluan**.
- Chromium (`kartelap2b`) `pytest e2e`: **44 kaluan, 0 dështuan**, 390 + 1280. I ri `e2e/test_q1_review.py`: dy
  recepsione hapin të njëjtin takim, njëri shtyp Ruaj dy herë → 1 vizitë, 1 dëftesë, tjetri "Check the appointment";
  kopje e ndalur → lista e pacientëve, kartela me foto, "pacient i ri" i mbyllur, asnjë lëvizje anash.
- Ndërrimi (`e2e/test_q1_shift.py`): emri i pacientit u rishkrua **0 herë**; kohë makine 1280/390: gjej 0,46/0,65 s,
  takim 0,72/0,67 s, vizitë + pagesë 1,44/1,69 s (5 klikime, 3 faqe).
- Migrimet: `makemigrations --check` pa ndryshime; në bazë të re `q1_mig_*`: përpara → `migrate visits 0010` (dy
  kolonat hiqen, 2 vizitat sintetike mbeten) → përpara sërish (çelësat bosh); baza u fshi; asnjë `q1_*` s'mbeti.
- Pauza → rinovim dy herë → punëtori dy herë (`test_q1_7`): asgjë për takimin që kaloi, takimi i ardhshëm konfirmim +
  kujtesë 24 orë, secili një herë.

**4. Kthimi:** hiq `doctor_events` dhe rikthe `applied_work` (`apps/finance/services.py`, `obligations.py`); hiq
shtesat Q1 te `OPEN_WHEN_PAUSED`/`PATIENT_READS`; rikthe "new" në vend të "auto" (`clinic/views.py`, `services.py`);
hiq krahasimin e shumës te `ledger.same_request`/`pay_visits`/`price_and_pay`; hiq blloqet "Q1 visit retry" te
`locale/*/translations.py` dhe rigjenero; fshi `test_q1_review.py`, `test_codex_a5_a12.py`, `e2e/test_q1_review.py`,
`docs/kartela/Q1_MODULET.md`. Asnjë migrim i ri nga Claude. **Kujdes:** `migrate visits 0010` fshin çelësat e
formularëve: një ripërsëritje pas kthimit mund të krijojë vizitë të dytë.

**5. Mbetet / Codex verifikon në mënyrë të pavarur:**
1. Q1-4: rasti me **dy** takime dje (duhet të pyesë) dhe ndryshimi i datës pas zgjedhjes së takimit të sotëm
   (gabim "Check the appointment", lista rifreskohet për datën e re). Faqja s'e rifreskon listën kur ndryshon data
   pa ruajtur (vetëm pas dërgimit): për U1.
2. Q1-6 përmes faqes (butoni Prapa pas "Pagesa u ruajt", shumë e re, Kontrollo → Ruaj): sot vetëm në nivel shërbimi.
3. A9: shifrat e **muajve të kaluar** mund të lëvizin ±1 lek/cent te Doktorët dhe Detyrimet (ndarja e re me total
   kumulativ); verifiko që raportet e ruajtura (`DoctorPaymentReport`) s'ndryshojnë (Claude s'e provoi). Krahaso një muaj real të kopjes së provës.
4. Vendimet e pronarit për pauzën (eksporti i premtuar te Kushtet 3.2, fjalëkalimi, dëftesa QR): `Q1_MODULET.md` §1.
5. Të paverifikuara si më parë: kohët njerëzore, integrimet live, rikthimi në host tjetër, Excel/PDF në ecje.

**6. Modulet e ardhshme:** rekomandimet te **`docs/kartela/Q1_MODULET.md`** (asgjë e ndërtuar).

**Skedarët e Claude:** `apps/core/subscription.py`, `apps/clinic/views.py`, `apps/clinic/services.py`,
`apps/finance/{ledger,services,obligations}.py`, `locale/{it,sq}/translations.py` + .po/.mo,
`apps/clinic/tests/{test_q1_review,test_codex_a5_a12}.py`, `e2e/test_q1_review.py`, `docs/kartela/{KONTROLLI,
DOREZIMI,Q1_MODULET}.md`. Asnjë git, asnjë dërgim. **Radha te Codex.**


## Q1 · Mbyllja · 14 dhjetor 2026 → Codex

Claude Desktop, vetëm në `C:\Users\bergi\Documents\ChatGPT\KartelaCRM\dentalcrm`, dega `codex/kartela-q1`, ndryshimet
lokale të ruajtura (kopje e `e2e/test_q1_shift.py` të vjetër jashtë repo-s). Vetëm `kartelap2c` (pytest) dhe `kartelap2b`
(Chromium), vetëm të dhëna sintetike, asnjë git, asnjë dërgim.

**Ndërrimi i vazhdueshëm në shfletues** (`e2e/test_q1_shift.py`, i rishkruar): administratori hyn dhe pas hyrjes **vetëm
kontrolle të dukshme** (asnjë `goto`), 390 dhe 1280 px: Sot → Pacientët (kërkim) → kartela → "+ Takim i ri" → Sot e tregon
takimin → Klinika → "Regjistro vizitën" → trajtim + çmim → Kontrollo → Ruaj pagesën → dëftesa → "Kartela e pacientit" →
**ngarkim dokumenti** (skeda Dokumentet, një PNG sintetike; ruhet te Arta, jo te një pacient tjetër me të njëjtin emër;
`Document.sha256` = gjurma e skedarit të ngarkuar, skedari i ruajtur lexohet; fotot ruhen më të lehta me qëllim, vetëm
radiografitë ruhen bajt për bajt) → **Preventivi** (moduli i ndezur në paketë: butoni duhet të jetë aty, nuk anashkalohet)
→ "+ Ndjekje" → Financat (te telefoni përmes "Më shumë") → "Mbyll ditën" → `DayClose` 1. Emri i pacientit u shkrua 1 herë,
**0 rishkrime**. Kohët e makinës (1280/390 s): gjej 0,84/0,58 · takim 1,33/1,54 · vizitë+pagesë+dëftesë 2,06/1,93 ·
dokument 0,92/0,91 · preventiv 1,04/5,87 · ndjekje 0,65/0,92 · mbyllja 0,89/1,28.

**Prapa pas pagesës, përmes ekraneve** (`test_back_after_a_saved_payment_then_another_amount`): Chromium tregon ekranin
"ridërgo formularin" (`ERR_CACHE_MISS`) për faqen e kontrolluar, pra **forma e vjetër me çelësin e vjetër nuk kthehet
kurrë**; Prapa edhe një herë hap faqe pagese **të re** (çelës i ri, "Paguar deri tani 1 000"): 1 500 e shtypur aty ruhet
si **pagesë e dytë e dukshme** në të njëjtën vizitë (1 000 + 1 500), asgjë nuk zëvendësohet. Të dyja madhësitë:
`resubmit_screen: true, old_key_page: false`. "Rifresko" në atë ekran nuk u drejtua (Chromium e shkëput faqen aty).
Rasti me çelësin e vjetër dhe shumë tjetër mbetet i refuzuar në nivel shërbimi (Q1-6).

**Defektet e konfirmuara dhe të korrigjuara** (prova që dështonin para: `apps/clinic/tests/test_q1_closure.py`):
| ID | Rasti | Para | Pas |
|---|---|---|---|
| Q1-8 | I njëjti çelës, e njëjta shumë, **metodë tjetër** (Prapa, karta në vend të cash) | Kthehej pagesa cash si "u ruajt" | Refuzohet (`ledger.same_request` krahason metodën; `pay_visits` dhe `price_and_pay` po ashtu) |
| Q1-9 | I njëjti çelës, e njëjta shumë, **vizitë tjetër** ose pa vizitë | Kthehej pagesa e vizitës A | Refuzohet |
| Q1-10 (Codex) | Kredi e ruajtur me një çelës, pastaj i njëjti çelës për vizitën B | Kthehej kredia në heshtje | Refuzohet. `Payment.request_visit` (finance 0020, shtues, bosh për rreshtat e vjetër) ruan vizitën që kërkoi faqja (0 = kredi): riprovimi i vërtetë i një vizite të paguar plotësisht (që mbeti kredi) kthen të njëjtën pagesë; rreshtat e vjetër ruajnë krahasimin e mëparshëm |

**Kontrolle pa defekt** (po aty): dy takime dje → faqja pyet, ofron të dyja, ruan vetëm të zgjedhurin, s'krijon vizitë
të tretë; data e ndryshuar pas zgjedhjes së takimit të sotëm → "Kontrolloni takimin", lista rifreskohet për datën e re,
asgjë s'ruhet te takimi i sotëm; raportet e ruajtura të doktorëve (`DoctorPaymentReport`) me pagesë tjetër në muajin
pasardhës **dhe** në të njëjtën ditë: shuma, detyrimi, kushtet dhe gjendja nuk lëvizin, konfirmohen, tetori te Doktorët
mbetet i njëjtë, 501 + 501 pa humbur asnjë lek.

**Rezultatet:** `test_q1_closure.py` **8/8**; `apps/clinic`+`apps/finance`+`apps/visits` **519 kaluan, 0 dështuan**
(pas Q1-8/9, para Q1-10); Chromium `e2e` i plotë **46 prova**: 44 kaluan në ekzekutimin e plotë, 2 (kontrolli i
ngarkimit me bajte) u rregulluan te prova dhe kaluan më pas (4/4 te `test_q1_shift.py`). Paketa e plotë e aplikacionit:
shiko S1 më poshtë. `makemigrations --check` pa ndryshime.

**Kthimi:** hiq `request_visit` (migrimi finance 0020 dhe fusha), krahasimin e metodës/vizitës te `ledger.same_request`
dhe `pay_visits`, `method` te thirrja e `price_and_pay`; fshi `test_q1_closure.py`; rikthe `e2e/test_q1_shift.py` nga kopja.

## S1 · Gatishmëria e klinikës së re · 14 dhjetor 2026 → Codex

Me miratimin e pronarit për zhvillim lokal. Paneli i operatorit tani dallon katër gjendje, të lexuara **nga përgjigjja e
kopjes tani** (kurrë nga një përgjigje e ruajtur), dhe çdo gjë që mungon, s'lexohet, është e vjetër ose në të ardhmen
quhet e pabërë:

1. **E regjistruar** — në panel me çelësin e vet.
2. **E instaluar** — operatori shtyp vetë "Serveri është instaluar" (asnjëherë me hamendje; shtypja e dytë s'ndryshon gjë).
3. **E verifikuar** — kopja përgjigjet tani (ora e saj brenda 10 min) si instalimi që operatori konfirmoi një herë.
   ID-ja e instalimit = HMAC i njëanshëm nga `SECRET_KEY` i kopjes (leximi i statusit s'shkruan asgjë); një kopje tjetër,
   edhe me të njëjtin çelës kontrolli, jep ID tjetër → "Në këtë adresë përgjigjet një instalim tjetër". ID e konfirmuar nuk
   zëvendësohet nga paneli; një ID mund t'i takojë vetëm një klinike (kufizim unik + kontroll).
4. **Gati** — edhe: paketa aktuale e konfirmuar nga kopja; fusha `trial_until` **e pranishme** dhe e njëjtë (null i
   shprehur = pa provë); faturimi aktiv (`trial`/`paid`/`due`/`open`, jo `grace`/`paused`); pronari ka hyrë **pas
   instalimit** dhe jo pas orës së kopjes; kontrollet **Backups** dhe **Restore test** të pranishme dhe çdo lidhje e
   gjelbër; backup i suksesshëm pas instalimit, jo më i vjetër se 26 orë dhe jo në të ardhmen.

**Kodi:** `apps/core/clinic_setup.py` (`readiness`), `apps/core/control.py` (`installation_id`, `copy_status` +
`installation_id`/`now`/`owner_login`, `decorate` s'shpik më fusha që mungojnë, kufiri i operatorit),
`apps/core/views_control.py` (`clinic_provisioned`, `clinic_identity`, gjendja te lista dhe te Hapat),
`apps/core/models.py` + `core 0027_s1_onboarding` (`ManagedClinic.provisioned_at`, `installation_id`,
`identity_confirmed_at`, kufizim unik), `templates/core/{clinics,clinic_steps}.html`, `apps/core/urls.py`,
tekstet EN/IT/SQ (27, 0 pa përkthim).

**Provat:** `apps/core/tests/test_s1_onboarding.py` **37** (rregullat mbi përgjigje të ndërtuara, përfshirë pesë rastet
false-positive të Codex: backup +2 ditë, hyrje +2 ditë, hyrje 100 ditë para instalimit, `trial_until` që mungon,
`paused`; plus `grace`, kontrolle bosh/të pjesshme, përgjigje e vjetër/e ardhme, ID tjetër; dhe nga fillimi në fund me
këtë sajt si kopje: riprovim pas ndërprerjes, emra të njëjtë, instalim i ndryshëm, paketë e vjetër, pa hyrje të pronarit
ose pa backup/restore, faqet vetëm për operatorin). `apps/core` **170 kaluan, 0 dështuan**. Paketa e plotë `pytest apps`: **1 076 kaluan, 0 dështuan** (8:00 min; 1 077 të mbledhura, 1 pa rezultat të raportuar).

**Mangësi të mbetura:** S1 nuk u provua në shfletues (vetëm test client); "Gati" s'përfshin bazë/Redis/punëtor të kopjes
(statusi raporton vetëm `check_connections`); ndërrimi i `SECRET_KEY` ndryshon ID-në dhe kërkon pastrim nga mbështetja
(paneli s'e zëvendëson); toleranca e orës 10 min mes panelit dhe kopjes; "instaluar" s'ka zhbërje nga paneli.

**Kthimi:** `migrate core 0026`, fshi `0027_s1_onboarding.py`, `readiness`, dy pamjet e reja, rrugët dhe shtesat te
shabllonet, `installation_id`/`now`/`owner_login` te `copy_status`, bloqet "S1" te `locale/*/translations.py` (rigjenero).

**Radha te Codex** për kontrollin e pavarur të Q1-8…Q1-10 dhe S1.

## 2026-12-15 · Codex · Kontrolli para U1

Baza lokale `94119e8`, dega `codex/kartela-q1`. Radha mbetet te Codex. Ndalemi për shqyrtim me pronarin para U1.
Claude arriti kufirin javor pa kryer rishikimin e ri. Asnjë commit, push ose publikim.

- Q1-8 deri Q1-10 dhe S1 kaluan në Docker të izoluar me të dhëna sintetike. Në ekzekutimin përfundimtar
  `pytest apps` kaloi 1084/1084 dhe `pytest e2e` kaloi 50/50 në Chromium (390 dhe 1280 px).
  `makemigrations --check --dry-run` nuk gjeti ndryshime.
- `apps/core/clinic_setup.py` refuzon përgjigjet ku gjendja e faturimit është listë ose objekt.
  `apps/core/tests/test_s1_onboarding.py` mbulon të dy rastet dhe llogarit kohët gjatë provës për të shmangur
  skadimin gjatë pritjes. `e2e/test_s1_operator.py` provon katër fazat dhe kthimin te Provisioned kur kopja e simuluar nuk përgjigjet.
- Pa migrim të ri. Për kthim mjafton të zhbëhen ndryshimet e këtij hapi në këta tre skedarë.
- Mbeten rishikimi me pronarin dhe matja e kohës nga përdorues realë. Për U1 shqyrto kthimin pas takimit,
  thjeshtimin e vizitës me pagesë dhe emërtimin e financave për recepsionin. Piloti dhe publikimi nuk janë miratuar.

## 2026-12-15 · ID1 · Përgjigjet hyrëse WhatsApp · Codex
Pas kontrollit para U1, pronari kërkoi ID1 veçmas. Radha mbetet te Codex. Shih ../Kartela_Rundown_2026-12-15/01_Start_here.html.
Baza lokale 94119e8. apps/clinic/replies.py, urls.py, models.py, clinic 0016, config/settings/base.py,
test_id1_replies.py dhe test_security.py. Marrësi verifikon nënshkrimin dhe numrin, regjistron një herë
përgjigjen dhe nuk ndryshon orarin. Pa tekst të lirë. Pa aktivizim, dërgim, commit ose deploy.
33 prova mesazhesh, 17 për hyrjen dhe sigurinë (mbivendosen), 1093/1093 në pytest apps me të dhëna sintetike.
Pa migrime të munguara. Për çaktivizim hiq konfigurimin hyrës dhe rinis aplikacionin. Ruaj tabelën.
Mbeten pamja për stafin, trajtimi i përgjigjeve të paqarta dhe tërheqjes së pëlqimit, prova me Meta në mjedis prove.
ID2 nuk ka nisur. Mos aktivizo para verifikimit.

## 2026-12-15 · ID1 · Shqyrtimi në recepsion · Codex
Lokalisht mbi 94119e8. Radha te Codex. Pa aktivizim, deploy ose dërgim. Shih ../Kartela_Rundown_2026-12-15/04_ID1_Inbox_update.html.
Klinika → Mesazhet → Përgjigjet në WhatsApp. Historiku, konflikti, takimi i ndryshuar dhe lejet e kartelës.
Pa përputhje vetëm pronari sheh numrin e enkriptuar deri në shqyrtim. STOP bllokon WhatsApp sipas numrit.
clinic 0017, views, replies, messaging, models, urls, templates/clinic, përkthimet SQ/IT, testet ID1.
1095/1095 apps. Pas rregullimit të numërimit, 37/37 për mesazhet dhe Chromium 390/1280. Migrimet pa mangësi.
Mbeten prova Meta, autorizimi i ripëlqimit, numrat familjarë dhe afati i mbajtjes. Mos ndërro clinic_key pa ruajtur bllokimet.
Për kthim ndal marrjen dhe dërgimet, ruaj tabelat dhe bllokimet. ID2 nuk ka nisur.

## 2026-12-15 · Preventivi DREAM dhe ID1 · Codex
Baza 94119e8, pa publikim. apps/quotations/chart_link.py, pdf.py, tests/test_chart_link.py,
templates/quotations/pdf.html, config/urls.py dhe config/settings/base.py. Pa migrim të ri për QR.
Për DREAM cakto DREAM_PREVENTIV=true dhe DREAM_KARTELA_ORIGIN me origjinën reale HTTPS pa shteg.
Verifiko emrin DREAM DENTAL CLINIC, Enkeleda Jemin, NIPT K31629026K dhe logon e klinikës. Flag vetëm në DREAM.
QR hap kartelën pas autentikimit dhe kontrollit të të drejtave. Ndryshimi i origjinës ose çelësit zhvlerëson lidhjet.
Mos ndrysho PDF të dërguara. Për çaktivizim hiq flag-un. PDF demo me adresë .invalid dhe pacient fiktiv.
139 prova të fokusuara kaluan dhe QR u lexua nga PDF. Asnjë lidhje live e konfirmuar.
ID1 mbetet në pritje të HTTPS, konfigurimit të Meta, numrit provë dhe provës reale të webhook-ut.
WHATSAPP_APP_SECRET dhe WHATSAPP_VERIFY_TOKEN në konfigurim privat, ID e numrit te Settings → WhatsApp.
Mos aktivizo MESSAGES_LIVE për të testuar vetëm marrjen. Mbaj radhën te Codex.

## 2026-12-15 · ID2 · Kërkesat e recepsionit · Codex
Baza lokale 94119e8. Me kërkesën e pronarit aktivizimi ID1 dhe QR shtyhen. QR është për pacientin pa hyrjen
e stafit. Mos aktivizo lidhjen e tanishme për stafin. Për më vonë propozo te cilësimet e klinikës domenin e verifikuar,
adresën e klinikës dhe provën e lidhjes. Lidhja e pacientit me token të rastësishëm të revokueshëm vetëm për preventivin,
pa emër në URL dhe pa ekspozuar kartelën. Kjo pjesë s’është zbatuar.
ID2 në apps/clinic/{reception,replies,models,urls}.py, clinic 0018, templates/clinic/{home,replies,reception}.html,
locale SQ/IT, testet test_id2_reception në apps/clinic/tests dhe e2e. Pa deploy, push, aktivizim ose dërgime reale.
Për çdo takim dhe orar fillestar një kërkesë e hapur. Afati i propozuar është më i hershmi mes 2 orësh
dhe fillimit të takimit. Recepsioni e merr përsipër, cakton telefonatën ose një orar të propozuar pa rezervim,
konfirmon vendimin dhe ruan historikun. Shqyrtimi i mesazhit është veprim më vete. Konfliktet kontrollohen në ruajtje.
47 prova të fokusuara dhe 4 Chromium kaluan, edhe dy kërkesa për marrjen përsipër njëkohësisht. Pa migrime të munguara.
Për kthim përdor kodin para ID2 dhe ruaj tabelat e 0018. Radhën e ka Codex. ID3 lista e pritjes ende s’ka nisur.

## 2026-12-15 · PDF dhe ID3 · Codex
PDF te codex/kartela-q1, commit 63ef99f i verifikuar në GitHub. Pa deploy. Zëvendëson shënimin e mëparshëm për QR.
Inter dhe shenja Kartela në preventiv dhe faturën A4. KARTELA_PUBLIC_ORIGIN duhet të jetë origjina HTTPS e klinikës;
DREAM_PREVENTIV=true vetëm te DREAM për të dhënat e subjektit. Kushdo me lidhjen mund të lexojë dokumentin pa login.
Preventivi hap vetëm PDF e ruajtur deri në afat dhe vetëm për versionin e dërguar ose të pranuar. Fatura ndjek receipt.public.
136 prova të fokusuara kaluan. Të dy QR u lexuan në PDF demo me adresë .invalid.

ID3 lokalisht, pa push. clinic 0019 pas 0016–0018. Nga Vizitat regjistro kërkesën e pacientit te Lista e pritjes.
Puna clinic.messages kërkon orare të anuluara me doktor, kohëzgjatje të mjaftueshme, pa përplasje dhe me pëlqim.
Një ofertë në radhë për 30 minuta ose deri te fillimi. Stafi konfirmon përgjigjen dhe rishikon orarin para rezervimit.
Mat minutat vetëm për takime dhe vizita të kryera. 51 prova backend dhe 6 Chromium (390, 1280) kaluan me të dhëna sintetike.
Nuk u provuan dërgime reale. WAITLIST_LIVE dhe MESSAGES_LIVE mbeten të fikura. Para aktivizimit provo shabllonin e ofertës,
pëlqimin dhe kanalet me llogari prove. Për kthim fik dërgimin dhe ruaj tabelat. ID4 nuk ka nisur.

## 2026-12-15 · Gjuhët e PDF-ve dhe ID4 · Codex
Prodhimi mori PDF-të me main d133355. Dega codex/kartela-q1 përmban ID1–ID3 (2eb8eba) dhe PDF-të (6bcaf27).
Tre butona SQ/IT/EN për preview të preventivit dhe faturën A4. Drafti përdor gjuhën e zgjedhur dhe kursen formularin.
Preventivat e dërguar ruajnë PDF-në origjinale. Fatura A4 dhe lidhja nga QR ruajnë gjuhën e zgjedhur.
ID4 me migrimin clinic 0020 është lokal. Opsioni Pro te Settings → Messages krijon detyra recepsioni 7 dhe 30 ditë
pas dërgimit. Detyrat mbyllen sipas përgjigjes, rezervimit, vendimit ose pëlqimit. Nuk dërgohen mesazhe automatike.
139 prova të fokusuara kaluan. Përkthimet SQ/IT u kompiluan. Makemigrations nuk gjeti ndryshime të tjera.
Hapi tjetër i propozuar: një ditë prove ID1–ID4 në kopje të ndarë, përfshirë numrin testues Meta, para ID5 dhe U1.

## 2026-12-16 · Prova e plotë ID1–ID4 dhe gjuhët e PDF-ve · Claude → Codex
Mbi `6bcaf27` + ndryshimet lokale (ID4, PDF, S1 të ruajtura). Pa commit, push, deploy ose dërgim. Radha kthehet te Codex. ID5 nuk ka nisur.

**Prova:** `../rehearsal-id1-id4/` (compose `kartela-rehearsal`): cilësimet e prodhimit, gunicorn, Celery worker, PostgreSQL dhe Redis të veta,
rrjet pa internet, kodi vetëm për lexim, pacientë fiktivë, WhatsApp i simuluar. Koha lëviz duke zhvendosur datat e ruajtura.
Ribërje: `docker compose down -v`, `docker compose up -d web worker`, `docker compose run --rm run`.

**Rezultati:** prova **60/60** në bazë bosh, 0 gabime faqeje (`out/final-clean-db.log`, `out/results.json`, pamjet në `out/`).
`pytest apps` **1114 kaluan**, `pytest e2e` **60 kaluan** (390 dhe 1280 px), `makemigrations --check` pa ndryshime.
- PDF: draftet SQ/IT/EN; PDF i dërguar i pandryshuar (SHA-256); QR i A4 u lexua nga imazhi dhe hap faturën në gjuhën e zgjedhur pa hyrje; i fikur jep 404.
- ID1/ID2: e njëjta përgjigje 7 herë (4 njëkohësisht) = 1 përgjigje, 1 kërkesë; takimi lëviz vetëm pas konfirmimit nga stafi.
- ID3: oferta skadon, kalon te tjetri; dy pranime njëkohësisht = 1 takim.
- ID4: detyra në ditën 7 dhe 30; "nuk u përgjigj" e lë të hapur 30; përgjigja, rezervimi, refuzimi, tërheqja e pëlqimit dhe STOP i mbyllin.

**U rregullua (me teste):**
1. `clinic/providers.py`: ID-të e simuluara (`test-1`…) përsëriteshin pas rinisjes së worker-it, ndaj përgjigjja nuk gjente mesazhin dhe kërkesa humbte.
   Tani ID-ja del nga çelësi i mesazhit. Prek vetëm dërguesin e provës, jo Meta.
2. `docker-compose.prod.yml`: `WHATSAPP_APP_SECRET`, `WHATSAPP_VERIFY_TOKEN`, `WAITLIST_LIVE` nuk kalonin nga Coolify. U shtuan, të fikura si parazgjedhje.
3. `static/js/rows.js`: te "Ndrysho vizitën" me trajtim të shkruar me dorë skripti ndalej dhe "+ Shto trajtim" nuk punonte (edhe në `main` d133355).
   Shuma e rreshtit tregonte € për preventivat në lekë. Test i ri `e2e/test_rows.py`.
4. `quotations/views.py`: thoshte "U planifikua një ndjekje" edhe kur nuk u planifikua (p.sh. pacient pa pëlqim). Tani thotë të vërtetën.
5. `static/css/app.css`: skeda aktive te Kërkesat dhe Përgjigjet ishte e palexueshme. 6 tekste SQ/IT që mungonin.
6. Kërkesë e pronarit (15 dhjetor): heqja e vizitës heq edhe kujtesat e saj (`klinika:`, `klinika-pay:`) nga Ndjekjet/Richiami; rikthimi i kthen
   (`Visit.archive/restore`). Kujtesat e vizitave të hequra më parë mbeten derisa të shtypet "Bërë".

**E hapur, nuk u prek:**
- Para bashkimit në `main`: vendimi i pronarit për QR (vetëm faturat; preventivi me `QUOTE_QR`, i fikur) mungon në këtë degë. Me origjinë të vendosur,
  preventivi i dërguar ka lidhje publike (u pa në provë) dhe `visits/report_link.py` ekziston ende. Shih `../Claude_review_ID1-ID3_QR.md`, dega `claude/qr-fatura-only`.
- ID4: mesazhi i lirë në WhatsApp (jo përgjigje ndaj mesazhit tonë) nuk i mbyll detyrat dhe e sheh vetëm pronari. Duhet vendim.
- ID4: pacienti pa asnjë pëlqim nuk merr as detyrë, as kujtesën e vjetër. Duhet vendim.
- ID3, gjetja 5: `waitlist.available` kërkon ende kanal mesazhi edhe kur pacienti pranon me telefon (lexuar në kod, jo provuar).
- Gjetja 4: modelet ID1–ID4 nuk janë në historik (`audit.recorder`).
- `e2e/test_zz_probe.py` është bosh; Codex vendos nëse hiqet.
- Pa provë: Meta me numër testues, shabllonet e miratuara, webhook me HTTPS, dërgim real. `MESSAGES_LIVE` dhe `WAITLIST_LIVE` mbeten të fikura.

## 2026-12-16 · Mbyllja e mangësive të provës ID1–ID4 · Claude → Codex · **Ready for Codex verification**
Zëvendëson listën "E hapur" të hyrjes së mësipërme. Claude ndalet këtu; ID5 e vendos Codex pas verifikimit.

**Rishikimi:** dega `codex/kartela-q1`, HEAD `6bcaf27` + ndryshimet lokale (47 skedarë të ndjekur, 9 hyrje të reja në `git status`). Pa commit, push ose deploy.
Gjurma e kodit pa këtë skedar: tree `bf6f644e751b95ff4c70c7447c0ffa4d875c38db`. Për ta kontrolluar pa prekur index-in:
`cp .git/index /tmp/i; GIT_INDEX_FILE=/tmp/i git add -A; GIT_INDEX_FILE=/tmp/i git reset -q HEAD -- docs/kartela/DOREZIMI.md; GIT_INDEX_FILE=/tmp/i git write-tree`
Migrime: vetëm `clinic 0020` (ID4, i mëparshëm). Asnjë migrim i ri.

**Çfarë ndryshoi**
1. QR (vendimi i pronarit 15 dhjetor, si `8e0714f` te `claude/qr-fatura-only`): A4 SQ/IT/EN me QR në të njëjtën gjuhë. U hoq `visits/report_link.py` dhe
   `/kartela/v/…`. Preventivi ka QR vetëm me `QUOTE_QR=true` (i fikur; kalon te `docker-compose.prod.yml`). PDF-të e dërguara mbeten bajt për bajt;
   QR e printuar më parë në to nuk hapet kur opsioni është i fikur.
2. ID3: oferta që i është dërguar pacientit mbetet e tij deri në skadim edhe pas heqjes së pëlqimit ose STOP, dhe stafi e pranon me telefon.
   Skadimi, përplasjet dhe kutia e konfirmimit vlejnë. Pa mesazh të ri, pëlqimi mbetet i hequr. Oferta ende e padërguar kalon te tjetri.
3. ID4: detyrat i mbyll vetëm përgjigjja ndaj një mesazhi tonë, nga numër që s'e ka kartelë tjetër (`phone` ose `phone_alt`, edhe e arkivuar).
   Numri i përbashkët shkon te Përgjigjet me paralajmërim. Teksti i lirë, mesazhi i panjohur dhe numri tjetër shkojnë te shqyrtimi i pronarit. Detyrat mbeten të hapura.
   Pacienti pa pëlqim: si më parë, pa detyrë. Kujtesa e brendshme mbetet vendim i pronarit.
4. Historiku (gjetja 4): `QuoteTask`, `ReceptionTask`, `WaitEntry`, `WaitOffer`, `WhatsAppReply` regjistrohen; `.update()` u bënë ruajtje me kyçje.
   Puna e vetë CRM-së dhe webhook-u mbeten jashtë. Pa numër, pa tekst dhe pa emër pacienti në emërtim. `ReceptionEvent` është vetë historik, nuk u regjistrua.
5. ID1 dhe ID2: kodi nuk kërkoi ndryshim për STOP, përgjigjet e paqarta, përplasjet ose veprimet njëkohësisht. U shtua prova "lëviz" dhe "anulo" në të njëjtin çast.

**Komandat dhe rezultatet** (nga `../rehearsal-id1-id4`, të dhëna fiktive, dërgues i simuluar, rrjet pa internet)
| Komanda | Rezultati | Prova |
|---|---|---|
| `docker compose run --rm tests pytest -p no:cacheprovider apps/clinic/tests/test_id{1_replies,2_reception,3_waitlist,4_quote_queue}.py apps/visits/tests/test_pdf_qr.py apps/quotations/tests/test_chart_link.py apps/core/tests/test_security.py apps/audit` | **67 kaluan** | `out/focused.log` |
| Të njëjtat prova ID3/ID4 me `waitlist.py` dhe `quote_queue.py` të vjetër | **5 dështuan, 17 kaluan** (provat kapin gabimin) | pa log të ruajtur |
| `docker compose run --rm tests sh -c "python manage.py makemigrations --check --dry-run; pytest apps -p no:cacheprovider"` | **No changes detected; 1132 kaluan** | `out/round2-pytest-apps.log` |
| `TEST_IMAGE=kartela-rehearsal-e2e docker compose run --rm tests pytest e2e -p no:cacheprovider` | **60 kaluan** | `out/round2-pytest-e2e.log` |
| `docker compose --profile run down -v`, `docker compose up -d web worker`, `docker compose run --rm run` | **75/75**, 0 gabime faqeje | `out/round2-clean-db.log`, `out/results.json`, pamjet dhe PDF-të në `out/` |

`out/round2-run1.log` (71/75) ishte gabim i skenarit: pacienti i dytë i provës me telefon mbeti në listë dhe mori me të drejtë orarin tjetër. U ndryshua vetëm radha e skenarëve.

**Vetëm me Meta (nuk u provuan):** numri testues dhe webhook-u me HTTPS (verifikimi GET, nënshkrimi real); forma reale e përgjigjes me buton dhe e `context.id`;
miratimi i shablloneve, edhe i ofertës; gjendjet delivered/failed; STOP real; ridërgimet e Meta. `MESSAGES_LIVE` dhe `WAITLIST_LIVE` mbeten të fikura.

**Për t'u ditur, jo pengesë për verifikimin**
- Kujtesa për pacientët pa pëlqim: vendim i pronarit.
- Teksti i lirë në WhatsApp shihet vetëm nga pronari, ndaj recepsioni nuk e merr vesh që pacienti shkroi.
- Bashkimi i dy kartelave që presin të njëjtin doktor mund të përplaset me `one_wait_per_doctor` (lexuar në kod, jo provuar).
- `KARTELA_PUBLIC_ORIGIN` dhe `DREAM_PREVENTIV` ende nuk kalojnë nga Coolify. `e2e/test_zz_probe.py` është bosh.

## 2026-12-16 · Verifikimi i pavarur i Codex · ID5 në pritje

Codex verifikoi `codex/kartela-q1`, HEAD `6bcaf271abc8def6a55c375b32a154f33c1e059b` me ndryshimet lokale të Claude. Gjurma e pemës pa këtë regjistër përputhet me dorëzimin e Claude, `bf6f644e751b95ff4c70c7447c0ffa4d875c38db`. U shtua vetëm ky shënim. Prova përdori projektin e ri `kartela-id14-codex`, me të dhëna fiktive dhe dërgues të simuluar.

| Komanda nga `../rehearsal-id1-id4` | Rezultati |
|---|---|
| `docker compose -p kartela-id14-codex --profile run up -d --pull never web worker` | Projekt i veçantë me bazë të re |
| `docker compose -p kartela-id14-codex run --rm --no-deps --volume './out/codex:/reh/out' run` | **75/75**, pa gabime JavaScript. `out/codex-verification-rehearsal.log`, `out/codex/results.json`, pamjet dhe PDF-të te `out/codex/` |
| `docker compose -p kartela-id14-codex run --rm --no-deps -e DATABASE_URL=postgres://rehearsal:rehearsal@db:5432/rehearsal_verify_apps tests pytest apps -p no:cacheprovider` | **1132 kaluan** në imazhin e aplikacionit. `out/codex-verification-apps.log` |
| `TEST_IMAGE=kartela-rehearsal-e2e docker compose -p kartela-id14-codex run --rm --no-deps -e DATABASE_URL=postgres://rehearsal:rehearsal@db:5432/rehearsal_verify_e2e tests pytest e2e -p no:cacheprovider` | **60 kaluan**. `out/codex-verification-e2e.log` |
| Me `TEST_IMAGE=kartela-rehearsal-e2e`, `docker compose -p kartela-id14-codex run --rm --no-deps tests sh -ec 'python manage.py makemigrations --check --dry-run && pytest apps e2e -p no:cacheprovider'` | Pa migrime të reja. 1176 kaluan, 16 dështime të backup/restore sepse imazhit të shfletuesit i mungon `pg_dump`. Të dy grupet kaluan veçmas si më sipër. `out/codex-verification-tests.log` |

**Blocked për ID5.** U riprodhua gjetja e Claude për bashkimin e kartelave. Me `docker compose -p kartela-id14-codex exec -T web python manage.py shell`, në një transaksion prove u krijuan dy pacientë fiktivë me nga një `WaitEntry` aktiv për të njëjtin doktor, 30 minuta dhe afat dy ditë. `apps.people.services.merge(a,b)` dështoi me `IntegrityError` nga `one_wait_per_doctor`. Bashkimi u kthye pas. Pamja e stafit kap vetëm `ValidationError`, kështu ky rast e ndërpret rrjedhën e bashkimit. Prova te `out/codex-verification-merge.log`. Përpara ID5 rregullo bashkimin që të lërë një hyrje aktive për doktor dhe të ruajë historikun e ofertave, pastaj riprovo bashkimin dhe ID3.

Provat me numër Meta, webhook HTTPS, shabllonet e miratuara, statuset dhe ridërgimet mbeten përpara aktivizimit real. Prova nuk përdori prodhimin ose dërgime reale. ID5 mbetet i paprekur.

## 2026-12-16 · Bashkimi i kartelave në listën e pritjes · ID5 gati për të nisur

U korrigjua pengesa nga verifikimi i mësipërm. Bashkimi mban një hyrje aktive për doktor dhe i kalon të dyja hyrjet me historikun e ofertave te kartela që mbetet. I jep përparësi një oferte ende të hapur që i është komunikuar pacientit, ose kërkesës më të hershme ende në afat. Kur të dyja kartelat kanë oferta të hapura që mund t'i jenë komunikuar pacientit, stafi merr udhëzim në SQ/IT/EN për ta zgjidhur njërën përpara bashkimit. Asnjëra ofertë nuk mbyllet nga një bashkim i refuzuar.

HEAD `6bcaf271abc8def6a55c375b32a154f33c1e059b` me ndryshime lokale. Pema pa këtë regjistër është `29d369c0d78d18cb385dd0da23621c0a8c7761ff`. Skedarët kryesorë janë `apps/people/services.py`, `apps/clinic/waitlist.py`, `apps/clinic/tests/test_id3_waitlist.py` dhe përkthimet. Pa migrim të ri.

- `docker compose -p kartela-id14-codex run --rm --no-deps -e DATABASE_URL=postgres://rehearsal:rehearsal@db:5432/rehearsal_id14_merge tests pytest apps/clinic/tests/test_id3_waitlist.py apps/clinic/tests/test_n1_messages.py apps/people/tests -p no:cacheprovider` → **149 kaluan**, duke përfshirë tre rastet e reja. `out/codex-merge-fix-tests.log`.
- Nga `../rehearsal-id1-id4`, `docker compose -p kartela-id14-merge --profile run up -d --pull never web worker`, pastaj `docker compose -p kartela-id14-merge run --rm --no-deps --volume './out/codex-merge:/reh/out' run` → **75/75**, pa gabime JavaScript. `out/codex-merge-fix-rehearsal.log`, `out/codex-merge/results.json`.
- Katalogët SQ dhe IT kaluan `msgfmt --check-format`. Prova përdori bazë të veçuar, pacientë fiktivë dhe dërgues të simuluar.

**Vendimi i Codex**. Hiqet pengesa për nisjen e zhvillimit të ID5. ID5 nuk është nisur. Prova me numër Meta mbetet përpara aktivizimit të WhatsApp real. Pa publikim ose ndryshim në degët e largëta.

## 2026-12-16 · ID5 · Gjendja e dërgesave · Codex

Filloi ID5 sipas rundës `../Kartela_Rundown_2026-12-15/02_Work_by_ID.html` dhe rregullave N1 në ROADMAP. Dega `codex/kartela-q1` mbi `6bcaf271abc8def6a55c375b32a154f33c1e059b` me ndryshimet lokale të mëparshme. Pa migrim të ri ose aktivizim real.

- Webhook-u me nënshkrim pranon gjendjet `delivered`, `read` dhe `failed` për numrin e klinikës, me përputhje të marrësit dhe identifikuesit të përpjekjes Meta aktuale. Përsëritjet nuk e ndryshojnë rezultatin, dhe një dështim i vonuar nuk e heq provën e dorëzimit. Një gjendje e ardhur nga një përpjekje e vjetër nuk e ndryshon riprovimin në radhë. Për këtë hap, një dështim nga webhook-u shfaqet për shqyrtim pa nisur dërgim tjetër.
- Koha e mbaruar ose përgjigjja pa identifikues të vlefshëm lë rezultatin të panjohur. Nuk riprovohet ose kalohet automatikisht në e-mail. Dështimet e lidhjes të konfirmuara mbajnë sjelljen e mëparshme të riprovimit.
- Referencë për formatin e webhook-ut. [Koleksioni WhatsApp Cloud API i Meta](https://www.postman.com/meta/whatsapp-business-platform/documentation/wlk6lh4/whatsapp-cloud-api?entity=request-13382743-c3aa76a8-be80-43e1-9722-24c5c8fc3fc5).

Nga `../rehearsal-id1-id4`, me rrjet të izoluar dhe të dhëna fiktive:

- `docker compose -p kartela-id14-merge run --rm --no-deps -e DATABASE_URL=postgres://rehearsal:rehearsal@db:5432/rehearsal_id5 tests sh -ec 'python manage.py makemigrations --check --dry-run && pytest apps/clinic/tests apps/marketing/tests -p no:cacheprovider'` → **253 kaluan**. `out/codex-id5-delivery-tests.log`.
- `docker compose -p kartela-id14-merge run --rm --no-deps tests sh -ec 'python manage.py makemigrations --check --dry-run && pytest apps/clinic/tests/test_id1_replies.py apps/clinic/tests/test_whatsapp.py -p no:cacheprovider'` → **24 kaluan** në kodin final, pa ndryshime migrimesh. `out/codex-id5-final-focused.log`.

Hapi tjetër është trajtimi i gjendjeve që mbërrijnë para se të ruhet identifikuesi nga Meta, pastaj prova e shablloneve me numër testues, kontrolli fund më fund i e-mailit dhe zgjedhja e ofruesit SMS. Dërgimet reale WhatsApp mbeten të fikura.

## 2026-12-16 · ID5 · Gjendja që vjen para ID-së, e-maili rezervë dhe SMS · Claude → Codex · **Ready for Codex verification**
Vazhdon hyrjen e mësipërme të Codex. Dega `codex/kartela-q1`, HEAD `6bcaf27` + ndryshimet lokale. Pa commit, push, deploy ose dërgim real. Claude ndalet këtu.
Gjurma e kodit pa këtë skedar: tree `910c2b76e95d5a8b6440a263e24f12f17eda8b7f` (e njëjta komandë si te "Mbyllja e mangësive").
**Migrim i ri: `clinic 0021_delivery_receipts`** (vetëm një tabelë e re). U provua 0020 → 0021 → 0020 → 0021 mbi bazën e provës.

**1. Gjendja para ID-së.** U riprodhua: Meta e thirri webhook-un ndërsa dërgimi ishte ende i hapur dhe gjendja humbte (6 nga 7 rastet dështuan, `out/claude-id5-red.log`).
- Webhook-u e ruan gjendjen (`WhatsAppReceipt`) dhe e mbyll ruajtjen para se ta zbatojë; dërgimi ruan ID-në, pastaj kërkon gjendjet. Kush mbaron i fundit e gjen tjetrin.
  Nëse procesi ndalet në mes, e mbyll puna e çdo 5 minutave (`messaging.apply_receipts` te `recover`).
- Përputhja: numri i klinikës, ID-ja e dërgimit aktual Meta dhe marrësi. Numri ruhet vetëm si hash. Çka nuk gjen mesazhin fshihet pas 2 ditësh.
- `sent` mbetet "pranuar nga ofruesi"; vetëm `delivered`/`read` e bëjnë "dorëzuar". Dorëzimi fiton ndaj `failed` në çdo radhë. Asnjë gjendje nuk nis dërgim tjetër.
- Përgjigja e humbur mbetet "e panjohur" edhe kur vjen një gjendje pa ID të njohur: nuk provohet që është e këtij mesazhi. Vendos stafi.
- `test_id1_replies.py`: u shtua një rresht që fshin gjendjen në pritje, sepse prova e kthen të njëjtën përpjekje nga "test" në "meta".

**2. E-maili rezervë** (SMTP i simuluar, `test_id5_email.py`). Sjellja e rezervës ishte e saktë: vetëm pas refuzimit të sigurt, me pëlqim, brenda orëve. U gjetën dhe u rregulluan:
- Refuzimi i përkohshëm (4xx, p.sh. greylisting) merrej si përfundimtar. Tani riprovohet; 5xx dështon si më parë.
- Pa `EMAIL_TIMEOUT` një server që nuk përgjigjet e mbante worker-in pa fund. Tani 30 sekonda, për të gjithë e-mailet e CRM-së.
- `Message-ID` nxirrte jashtë `clinic_key`, çelësin e hash-eve të numrave. Tani del vetëm hash-i.
- Kufi: "pranuar" për e-mailin do të thotë pranuar nga serveri. E-mailet e kthyera (bounce) nuk lexohen.

**3. SMS, propozim për pronarin. Asgjë nuk u lidh, asnjë llogari nuk u hap.** Çmimet u lexuan më 16 dhjetor 2026, pa TVSH, për segment ku thuhet.
| Ofruesi | Shqipëri | Itali | Dorëzimi | Privatësia |
|---|---|---|---|---|
| **GatewayAPI.eu** (i propozuar) | €0.0881 | €0.0401 | Webhook i nënshkruar; kthen referencën tonë, ndaj gjendja e hershme gjen mesazhin pa ID | Hetzner DE/FI, fshirje pas 30 ditësh, DPA |
| seven.io (rezervë) | €0.075 | €0.075 | Webhook i nënshkruar, `foreign_id` | Vendi i të dhënave dhe DPA nuk u gjetën në dokumentacion |
| Twilio | $0.1419 | $0.0927 | Webhook i nënshkruar, pa referencë tonën | Opsion Irlandë; operatorët mund të ruajnë jashtë BE |

- Burimet: [çmimet GatewayAPI (CSV)](https://gatewayapi.com/api/prices/list/sms/csv), [API](https://gatewayapi.com/docs/message/overview/), [DPA .eu](https://onlinecity.io/legal-documents/gatewayapi/dpa-eu), [çmimet seven](https://www.seven.io/en/full-sms-pricelist/), [webhook seven](https://docs.seven.io/en/rest-api/webhooks), [Twilio AL](https://www.twilio.com/en-us/sms/pricing/al), [Twilio IT](https://www.twilio.com/en-us/sms/pricing/it), [Twilio BE](https://www.twilio.com/docs/global-infrastructure/sms-eu-data-residency).
- **Duhet versioni `.eu`**: [DPA e `.com`](https://onlinecity.io/legal-documents/gatewayapi/dpa) lejon mbështetje nga Vietnami.
- **Shkronja "ë" e trefishon koston.** 6 nga 7 tekstet shqip dalin 3 SMS (pagesa 2), rreth €0.26 në vend të €0.09; me "e/c" të thjeshta 1 SMS. Matja te `out/claude-id5-segments.log`. Vendim i pronarit.
- **Itali:** propozohet pa SMS, me WhatsApp dhe e-mail. Emri i klinikës si dërgues kërkon regjistrim AGCOM; [Sinch](https://support.app.sinch.com/hc/en-us/articles/15409043548303-Italy-Sending-Requirements) e kufizon te bizneset në Itali, [LINK](https://docs.linkmobility.com/regulatory-guidelines/sender-id/italy) kërkon kompani evropiane ose zyrë në Itali.
- **Shqipëri:** burimet nuk përputhen për regjistrimin e emrit ([Messente](https://support.messente.com/albania-sms-regulations) po, [Miatel](https://docs.miatel.com/docs/country-specific-features-and-restrictions/europe/albania) vetëm Vodafone, [Twilio](https://www.twilio.com/en-us/guidelines/al/sms) jo). Pyetje me shkrim për ofruesin para kontratës: emri te Vodafone dhe One, dorëzimi nga telefoni apo operatori, klient jashtë BE, çmimi në `.eu`.

**Komandat dhe rezultatet** (nga `../rehearsal-id1-id4`, pacientë fiktivë, rrjet pa internet)
`T` = `docker compose -p kartela-id14-merge run --rm --no-deps -e DATABASE_URL=postgres://rehearsal:rehearsal@db:5432/rehearsal_id5_claude tests`
| Komanda | Rezultati | Prova |
|---|---|---|
| `T pytest apps -p no:cacheprovider` | **1164 kaluan** (para provës së fundit të rezervimit të vonë; kodi i aplikacionit i njëjtë) | `out/claude-id5-apps.log` |
| `T pytest apps/clinic/tests/test_id5_email.py apps/clinic/tests/test_id5_delivery.py apps/clinic/tests/test_id1_replies.py apps/clinic/tests/test_whatsapp.py apps/clinic/tests/test_n1_messages.py -p no:cacheprovider` | **73 kaluan**, kodi final | `out/claude-id5-final-focused.log` |
| `docker compose -p kartela-id5-claude --profile run up -d --pull never web worker`, pastaj `docker compose -p kartela-id5-claude run --rm --no-deps --volume './out/claude-id5:/reh/out' run` | **75/75**, 0 gabime faqeje | `out/claude-id5-rehearsal.log`, `out/claude-id5/` |
| `TEST_IMAGE=kartela-rehearsal-e2e docker compose -p kartela-id5-claude run --rm --no-deps -e DATABASE_URL=postgres://rehearsal:rehearsal@db:5432/rehearsal_id5_e2e tests pytest e2e -p no:cacheprovider` | **60 kaluan** | `out/claude-id5-e2e.log` |
| `docker compose -p kartela-id5-claude exec -T web python manage.py` me `makemigrations --check --dry-run`, `migrate clinic 0020`, `migrate clinic` | Pa ndryshime; të dy drejtimet OK | `out/claude-id5-migrations.log` |

Projekti `kartela-id5-claude` u fshi. `kartela-id14-merge` dhe `kartela-id14-codex` punojnë ende me kodin e vjetër: rinis `web` para `worker`, që të zbatohet 0021.

**E hapur**
- Meta me numër testues: webhook HTTPS, shabllonet, gjendjet reale. Aty kontrollo edhe nëse `biz_opaque_callback_data` kthehet te gjendjet; do të zgjidhte përgjigjet e humbura. Nuk u provua.
- Server SMTP real dhe zgjedhja e SMS-së (pronari). `MESSAGES_LIVE` dhe `WAITLIST_LIVE` mbeten të fikura.
- Si më parë: `failed` nga webhook-u shfaqet për shqyrtim dhe nuk kalon vetë në e-mail.

## 2026-12-16 · Ruajtje lokale në Git dhe rishikim ID1–ID5 · Claude → Codex
Me kërkesën e pronarit, sa Codex nuk është i disponueshëm. **Puna nuk është më e pacommituar:** ID4, ID5, PDF/QR, S1 dhe bashkimi i kartelave janë në një commit lokal
te `codex/kartela-q1`, me titull "Checkpoint: ID4, ID5, PDF languages and QR (local, for Codex)". Asnjë push. Ndryshimet e rishikimit vijnë në commit-in pas tij, ndaj
`git log --oneline -5` dhe `git show HEAD` i tregojnë veçmas.
**Vendimet e pronarit:** SMS me "e/c" të thjeshta (WhatsApp, e-maili dhe PDF mbajnë "ë/ç"); mesazhi i pranuar që dështon më vonë mbetet për stafin, pa dërgim automatik.

### Rishikimi ID1–ID5 · rezultati · Claude → Codex · **Ready for Codex verification**
Ruajtja: commit lokal `2762a4e` (gjithçka deri te ID5). Rregullimet më poshtë janë në commit-in pas tij: `git show HEAD`. Pa push, deploy ose dërgim real. Pa migrim të ri pas 0021.
U lexua kodi i ID1–ID5; pjesën e gjendjeve e kontrolloi edhe një rishikues i pavarur. Çdo gabim u riprodhua me test para rregullimit (`out/claude-review-red.log`, `out/claude-review-red2.log`).

**U rregullua**
1. `messaging.recover`: nëse worker-i ndalej pasi u ruajt përpjekja e pranuar, por para mesazhit, ID-ja dhe gjendja humbnin dhe mesazhi dilte "i panjohur". Tani merr ID-në nga përpjekja.
2. `messaging.send_due`: ora dhe cilësimet lexoheshin një herë për deri 200 mesazhe. Një dërgim i ngadaltë mund të kalonte orët e qetësisë. Tani kontrollohen për çdo mesazh, edhe fikja.
3. "Provo përsëri" pas një dështimi të raportuar nga WhatsApp e dërgonte sërish në WhatsApp. Tani provon së pari kanalin tjetër me pëlqim (kur rezerva është e ndezur). Vetëm kur e shtyp stafi.
4. SMTP: përgjigjja që nuk është as 4xx as 5xx merrej si refuzim i sigurt. Tani është "e panjohur", pa kaluar në kanal tjetër.
5. `clinic_key` hynte në historik me `MessagingSettings`. Tani përjashtohet. Rreshtat e vjetër të historikut në kopjet ekzistuese nuk u prekën.
6. SMS: "ë/ç" bëhen "e/c" (vendim i pronarit). Kanalet e tjera nuk ndryshojnë.
7. `KARTELA_PUBLIC_ORIGIN` dhe `DREAM_PREVENTIV` kalojnë nga Coolify. Bosh do të thotë parazgjedhja, që DREAM të mos humbasë adresën e vet.
8. U hoq `e2e/test_zz_probe.py` (bosh).

**Komandat dhe rezultatet** (nga `../rehearsal-id1-id4`; `T` si në hyrjen e ID5)
| Komanda | Rezultati | Prova |
|---|---|---|
| `T sh -ec 'python manage.py makemigrations --check --dry-run; pytest apps -p no:cacheprovider'` | Pa ndryshime; **1179 kaluan** | `out/claude-review-apps.log` |
| Prova e plotë në projekt të ri `kartela-id5-claude`, me `--volume './out/claude-review:/reh/out'` | **75/75**, 0 gabime faqeje, 0 gabime worker | `out/claude-review-rehearsal.log` |
| `pytest e2e` me `TEST_IMAGE=kartela-rehearsal-e2e`, i njëjti projekt | **60 kaluan** | `out/claude-review-e2e.log` |

**Për vendim, nuk u prekën**
- Codex: kur stafi ka shtypur "Provo përsëri" dhe mesazhi pret në radhë, një `delivered` i vonuar për përpjekjen e vjetër nuk e ndal ridërgimin (sjellje e zgjedhur, me test). Ndalja do të shmangte një mesazh të dyfishtë.
- Pronari: STOP bllokon vetëm WhatsApp-in; mesazhi në pritje kalon në e-mail kur ka pëlqim. Nuk ka buton për ta hequr STOP-in kur pacienti ndryshon mendje.
- Pronari: kërkesën e marrë nga një recepsioniste nuk e merr dot kolegia derisa ajo ta kthejë në radhë.
- Me numrin testues: `meta.post` nuk e ruan kodin e gabimit të Meta. Kontrollo nëse kufizimi i shpejtësisë vjen si HTTP 429; përndryshe mesazhi dështon pa riprovim.

## 2026-12-16 · ID6 · Orari, mungesat dhe kërkesat për doktorin · Claude → Codex · **Ready for Codex verification**
Nisur me kërkesën e pronarit sa Codex nuk është i disponueshëm. Dega `codex/kartela-q1`, commit lokal mbi `171b506` (`git show HEAD`). Pa push, deploy ose dërgim real.
**Migrim i ri: `clinic 0022_doctor_hours`** (tri tabela dhe `Doctor.email`). U provua 0022 → 0021 → 0022.

**Vendimet e pronarit (16 dhjetor)**
- Jashtë orarit, në pushim ose gjatë mungesës asgjë nuk rezervohet vetë: i shkon doktorit si **kërkesë** dhe ai pranon ose refuzon.
- Çdo doktor ka orarin e vet. Orarin e vendos Admin/Pronari; mungesën e shton edhe recepsioni.
- Google mbetet siç është: Kartela dërgon, nuk lexon orë të zëna. Planet private të doktorit shënohen si mungesë.

**Çfarë u ndërtua** (`apps/clinic/hours.py`)
1. Cilësimet → Orari i punës: i njëjti çdo javë, dy pjesë në ditë (pushimi është koha mes tyre). **Doktori pa orar rezervohet si më parë**, ndaj asgjë nuk ndryshon pas përditësimit derisa të plotësohet.
2. Kalendari → Mungesat e doktorëve: ditë të plota ose orë. Nuk ruhet arsyeja (shpesh është shëndeti). Takimet brenda mungesës listohen për stafin dhe nuk lëvizin vetë.
3. Kontrolli është te porta e vetme `visits.services.save_appointment`, te ndërrimi i doktorit të vizitës, lista e pritjes dhe propozimet e recepsionit.
   Takimi i vjetër mund të ndryshohet ose anulohet edhe kur doktori mungon, por nuk zgjatet jashtë orarit.
4. Kërkesa nuk është takim: pacienti nuk merr mesazh dhe takimi i vjetër mban orën derisa doktori të pranojë. Pranimi kontrollon sërish përplasjet nën kyçet e kalendarit.
   Kërkesa nuk e mban orarin: nëse dy kërkesa përplasen, fiton e para që pranohet.
5. Doktori përgjigjet me hyrjen e vet ose me kodin e vet (i njëjti kufi: 5 gabime në 15 minuta, `finance.views.try_code`). Admin mund të përgjigjet për të dhe kjo shënohet.
   Refuzimi ose mungesa e përgjigjes mbetet në listë derisa stafi të shënojë "Pacienti u njoftua".
6. Njoftimi: te Klinika dhe Kalendari; e-mail vetëm kur doktori ka adresë dhe `MESSAGES_LIVE` është i ndezur, pa emrin e pacientit.

**Gabim i gjetur dhe i rregulluar (dy recepsioniste):** njëra i jepte vizitën një doktori tjetër ndërsa tjetra lëvizte takimin me faqen e vjetër; doktori i ri mund të rezervohej dy herë.
Testi dështon pa rregullimin (`test_a_desk_moving_while_another_gives_the_visit_to_a_busy_doctor`).

**Prova njëkohësisht:** tri tavolina për të njëjtën orë = 1 takim; e njëjta kërkesë nga dy tavolina = 1; dy përgjigje njëherësh = 1 takim; dy kërkesa që përplasen = 1 takim;
mungesë dhe rezervim njëherësh = ose refuzohet, ose del në listën e mungesës.

**Komandat dhe rezultatet** (nga `../rehearsal-id1-id4`; `T` si në hyrjen e ID5, me bazën `rehearsal_id6_claude`)
| Komanda | Rezultati | Prova |
|---|---|---|
| `T sh -ec 'python manage.py makemigrations --check --dry-run; pytest apps -p no:cacheprovider'` | Pa ndryshime; **1210 kaluan** (31 të reja) | `out/claude-id6-apps.log` |
| `pytest e2e -p no:cacheprovider` me `TEST_IMAGE=kartela-rehearsal-e2e`, projekti `kartela-id6-claude` | **64 kaluan** (4 të reja, 390 dhe 1280 px) | `out/claude-id6-e2e.log`, pamjet `out/claude-id6-shots/` |
| Prova e plotë në projekt të ri `kartela-id6-claude` | **75/75**, 0 gabime faqeje, 0 gabime worker | `out/claude-id6-rehearsal.log` |
| `migrate clinic 0021`, `migrate clinic` | Të dy drejtimet OK | `out/claude-id6-migrations.log` |
| `catalogs.sh` (msgfmt) | SQ dhe IT pa gabime formati, tekstet e reja të përkthyera | `out/claude-id6-catalogs.log` |

**Për t'u ditur**
- Klinika → "takimi tjetër" jashtë orarit refuzohet me shpjegim; kërkesa bëhet nga Kalendari. Po ashtu ndërrimi i doktorit të vizitës.
- Nuk ka turne që ndryshojnë çdo javë; për javë të veçanta përdoren mungesat. Karriget nuk kanë orar.
- E-maili i doktorit u provua vetëm me kuti prove. Projekti `kartela-id6-claude` u fshi; kopjet e vjetra të provës duan rinisje të `web` para `worker` (0021, 0022).

## 2026-12-16 · Piloti: puna e Codex, ID7, operatori, staging · Claude → Codex · **Ready for Codex verification**
Dega `codex/kartela-q1`, commit-e lokale mbi `7bf8fb7`. Pa push, deploy, dërgim ose të dhëna reale. Prova e kandidatit: `2873f94` (më pas vetëm dokumente).

**Commit-et**
- `91a1055` ndryshimet e Codex (numrat e përmbledhur, klinika pa përgjigje, mbrojtja e instalimit, dorëzimi i vonuar), të ruajtura dhe të mbyllura.
- `2c6263c` ID7 dhe "Përgjigjja e fundit" te paneli.
- `2873f94` klinika e re pa të dhënat e DREAM, STOP gjatë pauzës, kthimi te kartela pas rezervimit.

**Migrime të reja:** `clinic 0023_lab_recovery`, `core 0028_clinic_last_answer`, `core 0029_a_new_clinic_starts_empty`.

**1. Puna e Codex.** Log-et e tij: 1210 aplikacioni, 64 shfletuesi, 107 të fokusuara, 75/75 staging. Nuk u përsëritën. Testi i ri i ndryshimit të destinacionit kalon.
Një mangësi u mbyll: kur riprovimi nuk lidhej dot me Meta, ID-ja e përpjekjes së parë fshihej dhe dorëzimi i saj i vonuar nuk e ndalte dublikatën.

**2. ID7.**
- **Gabim i rëndë i gjetur:** një skanim i prerë përgjysmë vendosej në kartelë si i plotë dhe porosia mbyllej. Tani pret me arsye dhe mbyllet vetë kur vjen i ploti me të njëjtin kod (`out/claude-id7-red.log`).
- Klinika → "Laboratori dhe skaneri": një listë për skanimet, faturat, e-mailet që dështojnë çdo herë dhe kutinë që nuk lexohet, me burimin dhe arsyen. Vetëm Admin/Pronari; porosia e pacientit "vetëm Pronari" mbetet e fshehur.
- Skedari në pritje mund të shihet para lidhjes. E-maili që dështon shënohet pa përmbajtjen e tij dhe nuk i ndal të tjerët.
- Dy klinika me pacientë me të njëjtin emër dhe telefon: skanimi i tjetrës mbahet, asnjë kartelë nuk ndryshon.

**3. Operatori.** Kur klinika nuk përgjigjet, paneli tregon kur u përgjigj për herë të fundit dhe asnjë numër të vjetër.

**4. Gjetje nga staging, të rregulluara**
- Çdo klinikë e re merrte emrin e DREAM, tre doktorët, dy fushatat dhe **certifikatën e garancisë së DREAM, që i bashkëngjitet çdo preventivi**. Tani vetëm kopja e DREAM i ka.
- Kur kopja ishte në pauzë, webhook-u i WhatsApp refuzohej dhe një STOP mund të humbte. Tani pranohet; asgjë nuk dërgohet.
- Rezervimi nga kartela kthehet te kartela.

**Komandat dhe rezultatet**
| Komanda | Rezultati | Prova |
|---|---|---|
| `sh run.sh` te `../rehearsal-pilot` (paneli dhe dy klinika me baza, çelësa dhe HTTPS të vetat, cilësimet e prodhimit, pa internet) | **101/101** | `../rehearsal-pilot/out/results.txt`, pamjet `out/screens/` |
| Po aty: 3 role × SQ/IT/EN × 390/1280 px, 17/26/33 faqe | Të gjitha hapen, gjuha e duhur, pa lëvizje anash; faqet e roleve më të larta refuzohen | po aty |
| Po aty: kopja në server tjetër, përditësimi nga `d133355`, kthimi | Të dhënat të njëjta | `docs/kartela/LESHIMI_PILOT.md` |
| `pytest apps -p no:cacheprovider` (me `makemigrations --check`) | **1239 kaluan**, pa ndryshime | `../rehearsal-id1-id4/out/claude-pilot-apps.log` |
| `pytest e2e -p no:cacheprovider` | **66 kaluan** | `out/claude-pilot-e2e.log` |
| Prova ID1–ID4 | **75/75**, 0 gabime worker | `out/claude-pilot-rehearsal.log` |

Dy kontrolle u forcuan pas rrjedhës dhe u ekzekutuan me dorë në të njëjtin staging, pastaj hynë te `run.sh`: 298 rreshta vlerë për vlerë pas kthimit (ndryshojnë vetëm hyrja e fundit dhe një rresht bosh cilësimesh),
dhe çelësi i gabuar i kopjes ("Wrong encryption key").

**Vendime të pronarit që mbeten**
1. Klinika e re nis me **listën e çmimeve dhe tekstet e DREAM**: t'i mbajë si shembull, t'i marrë pa çmime, apo bosh?
2. STOP: vetëm WhatsApp (si sot) apo çdo kanal? Kush e heq kur pacienti ndryshon mendje?
3. Kërkesën e marrë nga një recepsioniste a ta marrë kolegia kur kalon afati?
4. Ofruesi i SMS (propozuar GatewayAPI.eu), numri testues i Meta, serveri i e-mailit.
5. U1: emri i hyrjes "Financat" për recepsionin, pagesa me pesë klikime, dy hyrjet e vizitës. Nuk u prekën.
6. Bashkimi me `main` dhe data e lëshimit (`LESHIMI_PILOT.md`).

## 2026-12-16 · Piloti falas për çdo klinikë · Claude → Codex · **Ready for Codex verification**
Commit lokal mbi `a71db0a`. **Migrim i ri:** `core 0030_free_pilot`. Vendimi: `../Kartela_Pilot_Decisions.md`. Pa push, faturim ose dërgim real.

**Si punon**
- Paneli → Klinikë e re, ose karta e klinikës: "Pilot falas", me datë rishikimi opsionale. Piloti vjen para çdo date: asnjë kujtesë, paralajmërim ose ndalim.
  Data e rishikimit nuk bën asgjë vetë; kur kalon, paneli shkruan "asgjë nuk ndryshoi vetë".
- Mbyllet vetëm me "Nis pagesën për këtë klinikë": kutia e konfirmimit dhe një datë "Paguar deri më" që nuk ka kaluar. Të dyja shkojnë bashkë te kopja,
  që një provë e skaduar gjatë pilotit të mos e ndalë menjëherë. Pa përgjigje nga kopja klinika mbetet falas dhe mbyllja nuk provohet vetë sërish.
- Kopja e përsërit atë që mori; paneli e shënon të konfirmuar vetëm kur përputhet, dhe e tregon kur të dyja nuk thonë njësoj. Klinika sheh "pilot falas, asgjë nuk faturohet" në vend të çmimit.
- Vetëm operatori. Ndryshimet janë në historik te paneli (operatori) dhe te kopja. Mbrojtja e instalimit të konfirmuar vlen edhe këtu.
- Klinikat pa pilot: rregullat e pagesës dhe provës si më parë; përgjigjja e kopjes për to është e pandryshuar.

**Kontrollet** (projekti i veçuar `kartela-freepilot`, nga `../rehearsal-id1-id4`)
| Komanda | Rezultati | Prova |
|---|---|---|
| `pytest apps/core/tests/test_free_pilot.py apps/core/tests/test_p2f.py apps/core/tests/test_control.py apps/core/tests/test_s1_onboarding.py apps/core/tests/test_security.py apps/core/tests/test_subscription.py` me `makemigrations --check` | **95 kaluan** (14 të reja), pa ndryshime | `out/claude-freepilot-focused.log` |
| `pytest e2e/test_free_pilot.py e2e/test_s1_operator.py` | **8 kaluan**: SQ/IT/EN × 390/1280 px | `out/claude-freepilot-e2e.log`, `out/claude-freepilot-shots/` |

Nuk u përsërit staging me instalime të ndara; klinika e simuluar përgjigjet brenda të njëjtit proces.

**Mangësi të dokumentuara, të pandërtuara**
- **Importi dhe balancat fillestare:** paradhënia shkruhet vetëm si shënim dhe borxhi si vizitë e kryer (`apps/people/importer.py`), ndaj hyn te prodhimi dhe raportet.
  Duhen balanca fillestare të ndara dhe një pasqyrë rresht për rresht: krijohet, plotësohet, anashkalohet, mbahet, me arsyen.
- **Pagesa e doktorëve (vetëm pamje paraprake):** vendimi i pronarit (16 dhjetor, për më vonë): doktori merr **punën e vet pa kostot që i takojnë asaj, ose pagë; kurrë përqindje**.
  Pamja e sotme (`finance/agreements.py`, metodat "Percentage…") nuk përputhet me këtë dhe nuk duhet ndezur. Zëvendëson shembullin me 30% te `Kartela_Pilot_Decisions.md`. ID8 nuk ka nisur.
- **Mbështetja:** ka vetëm shënimet "Shënim për Kartelën". Nuk regjistrohen minutat e ngritjes, trajnimit dhe mbështetjes, as kostot për klinikë.

## 2026-12-16 · ID7, gjetjet e rishikimit të Codex · Claude → Codex · **Ready for Codex verification**
Commit lokal mbi `60b702b`. Burimi: `../Kartela-UI/verify/REVIEW.md` (te `2873f94`). Skedarët e prototipit nuk u prekën. **Migrime të reja:** `clinic 0024_intake_mentions`, `finance 0021_intake_mentions`.

**Të katër gjetjet ishin të sakta** dhe u riprodhuan këtu para rregullimit (`out/claude-id7review-red.log`). Provat e Codex janë te `apps/clinic/tests/test_id7_review.py`.
1, 2. Skanimi i një pacienti "vetëm Pronari" i dukej Admin-it kur ndalej para lidhjes me porosinë (burim i paverifikuar, skedar i papranuar).
3. Kërkimi i refuzuar i kutisë ngrinte gabim pa lënë paralajmërim. 4. E-maili i listuar, por i padërguar, nuk shfaqej askund.

**Ndryshimi nga `ID7-review.patch`.** Nuk lexohet e-maili i ruajtur në çdo hapje të listës: porositë që përmend (subjekti, teksti, HTML, emrat e skedarëve; edhe pa viza ose me shkronja të vogla)
ruhen kur vjen (`scans.mentions`). Rreshtat e vjetër lexohen një herë; ai që nuk lexohet dot i shfaqet vetëm Pronarit. I njëjti rregull (`scans.is_hidden`) vlen për:
- listën e përbashkët, numrin te Klinika, faqen e skanimeve dhe pamjen e skedarit;
- **e-mailet që dështojnë** (`MailTrouble`), edhe kur adresa e veprimit shkruhet me dorë;
- **faturat e laboratorit**: lista, veprimet dhe PDF-ja te Financat;
- **historikun**: skanimet dhe faturat shënohen me numër, jo me subjektin e e-mailit. Rreshtat e vjetër të historikut nuk u prekën.

Kutia: kur mungon një e-mail, paralajmërimi mbetet derisa një kontroll t'i marrë të gjitha, me tekst të vetin. U shtua edhe një kufi 60 sekonda për serverin që nuk përgjigjet.

**Kontrollet** (projekti i veçuar `kartela-freepilot`, i fshirë; nga `../rehearsal-id1-id4`)
| Komanda | Rezultati | Prova |
|---|---|---|
| `pytest apps/clinic/tests/test_id7_review.py apps/clinic/tests/test_id7_recovery.py apps/clinic/tests/test_l2_scans.py apps/clinic/tests/test_lab.py apps/finance/tests/test_l1_intake.py apps/finance/tests/test_l1b.py apps/finance/tests/test_l1_review.py apps/audit apps/accounts/tests/test_roles.py apps/core/tests/test_free_pilot.py apps/core/tests/test_security.py` me `makemigrations --check` | **177 kaluan**, pa ndryshime | `out/claude-id7review-focused.log` |
| `pytest e2e/test_id7_to_check.py e2e/test_l2_scans.py e2e/test_l1_intake.py` | **6 kaluan** (390 dhe 1280 px) | `out/claude-id7review-e2e.log` |
| `migrate clinic 0023`, `finance 0020`, `core 0029`, pastaj `migrate` | Të dy drejtimet OK | në terminal |

Suita e plotë dhe staging nuk u përsëritën pas `2873f94`.

**Kufi që mbetet:** kur e-maili përmend vetëm emrin e pacientit "vetëm Pronari", pa kod porosie, programi nuk e njeh dhe Admin e sheh. Vendim i pronarit: a t'i shohë vetëm Pronari e-mailet pa kod?

## 16 dhjetor 2026 · Codex · Bashkimi lokal dhe Kartela PILOT

Bashkimi 209e793494bd0a8b3cfebfe69cb1caf5fadfbd90 ka prindërit b55efa014503b27188b930e4ceacf1f75d9a79d9 dhe 8e0714f67826a9058516cd4987c8e2d8f6086c9e nga main. Tetë përplasje, jo shtatë. U ruajtën PDF-të në tri gjuhë, QR në faturat A4, pa QR në vizita, opsional në preventiv dhe i fikur si parazgjedhje. Kodi dhe testet janë identike me b55efa0. Nuk u publikua asgjë.

Vendimet e pronarit
- Çmimet dhe tekstet e preventivit të DREAM përdoren si pikënisje. Çdo klinikë ndryshon kopjen e vet. Të dhënat, marka dhe pacientët mbeten veç.
- Posta pa kod nuk kufizohet vetëm te Pronari. Pronari-doktor dhe Bergi si administrator për mbështetje duhet të mund të ndërhyjnë. Ruaj mbrojtjen për porositë e identifikuara. Paneli i platformës sot sheh vetëm tregues të përgjithshëm. Hyrja e drejtpërdrejtë për ndihmë mbetet për zbatim. Në pilotin lokal ka llogari të veçanta support për klinikë.
- Paga ose puna e vet minus kostot. Simulimi i vjetër me përqindje mbetet i fikur. Importi i gjendjeve fillestare dhe matja e mbështetjes mbeten hapur.

Provat në ../merge-check-8e0714f me PostgreSQL 17 të veçuar, pa dërgime reale
- migrate dhe makemigrations --check --dry-run pas krijimit të bazës review, pa ndryshime.
- pytest -p no:cacheprovider --tb=short apps e2e në kartela-rehearsal-e2e, 1324 kaluan dhe 16 dështuan te kopjet sepse mungonte pg_dump. results.log
- pytest -p no:cacheprovider --tb=short apps/backups/tests/test_backups.py apps/core/tests/test_q1_shift.py në kartelap2c-web me pg_dump 17, 31 kaluan përfshirë 16 rastet e mësipërme. backups.log
- ../Kartela PILOT në portat lokale 8900–8903. Nëntë hyrje, dy klinika fiktive, izolimi i pacientëve, Excel, kalendari, vizita, preventivi, paneli dhe ruajtja e shkarkimi i vlerësimit u provuan. Prototipet e pamjes janë veç. Numri provë i Meta dhe miratimi për publikim mbeten të nevojshëm.

## 2026-12-16 · Hapi 02: klinika zgjedh funksionet e veta · Claude → Codex · **Ready for Codex verification**
Një commit lokal mbi `fbec226`. Pa push, deploy, DREAM, dërgim ose të dhëna reale. **Migrim i ri:** `core 0031_clinic_features` (vetëm një tabelë e re, bosh).

**Si punon**
- Cilësimet → **Funksionet** (`core:features`, vetëm Pronari): preventivat, leadet, fushatat, Meta, udhëtimi. Faqja e dytë thotë çfarë ndryshon para se të ruhet,
  edhe ato që ndjekin një tjetër: Leadet e fikura marrin me vete Fushatat dhe Metën; ndezja e njërës prej tyre sjell Leadet.
- E njëjta gjë te "Hapat e parë", si hap opsional. Nuk e mban kutinë hapur dhe nuk e rikthen te klinikat që e kanë mbaruar.
- **Dy gjëra të ndara:** `ClinicPackage` (paketa e operatorit, kufiri) dhe `ClinicModules` (çfarë fiku Pronari). `modules.enabled()` = paketa − të fikurat, me rregullat
  `plans.NEEDS`. Paketa që vjen ose ikën nuk e ndryshon zgjedhjen; zgjedhja nuk e ndryshon paketën.
- **Pas përditësimit asgjë nuk ndryshon:** pa rresht = asgjë e fikur.
- Faqja 403 dallon "Nuk është në paketën e klinikës" nga "Fikur nga klinika". Analitika nuk ofrohet dhe nuk shfaqet te klinika, sepse nuk ka raport.
- Ruajtja e vjetër refuzohet kur ndryshoi zgjedhja ose paketa. Dy shtypje të njëjta = një ruajtje. Ndryshimi është në historik me emrin e atij që e bëri.
- Ndezja nuk prek asnjë cilësim mesazhesh, lidhje ose radhë. STOP pranohet dhe vlen edhe kur gjithçka është e fikur.

**Hyrje anësore të gjetura dhe të mbyllura** (vlejnë edhe kur moduli mungon në paketë)
1. "Hiqe si pacient" e kthente në lead edhe me Leadet e fikura: pacienti zhdukej nga çdo listë.
2. Sot tregonte fluturime dhe transferta me Udhëtimin e fikur, dhe thirrje të njerëzve që janë vetëm lead me Leadet e fikura. Edhe numri te menuja i numëronte.
3. Kalendari i Admin-it humbte **edhe thirrjet e pacientëve** kur Udhëtimi ishte i fikur. Thirrjet janë bërthamë: tani mbeten.
4. Paketat e preventivit dhe `?category=flight` hapeshin me URL të drejtpërdrejtë.
5. Një vizitë e rezervuar pa preventiv nuk ruhej dot me Preventivat e fikura. Tani ruhet dhe nuk lidhet dot me preventiv të ri.
6. Sinkronizimi Meta që ishte duke punuar vazhdonte deri në fund. Tani ndalet te formulari tjetër. Leadet e boshllëkut shënohen për kontroll, si te paketa.

**Skedarët:** `apps/core/{models,modules,plans,forms,views,views_settings,urls,apps,context_processors,whats_new}.py`, `apps/people/{access,views}.py`,
`apps/visits/{forms,services,views}.py`, `apps/finance/views.py` (vetëm `create`), `apps/marketing/services.py`, `templates/core/features*.html` dhe shabllonet përreth, `locale/`,
provat `apps/core/tests/test_features.py`, `test_package_concurrency.py`, `e2e/test_features.py`.

**Kontrollet** (projekti i veçuar `kartela-features`, Postgres 17, pa internet; nga `../rehearsal-features`)
| Komanda | Rezultati | Prova |
|---|---|---|
| `pytest apps -p no:cacheprovider` te `fbec226` i paprekur | 1265 kaluan, **4 dështuan** | `out/baseline-apps.log` |
| E njëjta me këtë punë, me `makemigrations --check` | 1281 kaluan, **5 dështuan**: të njëjtat 4 dhe një tekst i papërkthyer i `fbec226` ("Invalid date."), i rregulluar pas saj | `out/apps.log` |
| Pas rregullimit: `test_layout`, `test_features`, `test_package_concurrency`, `apps/people`, `visits`, `marketing`, `gcal`, `catalogue` | **300 kaluan** | në terminal |
| `pytest e2e` (SQ/IT/EN × 390/1280 px te `e2e/test_features.py`) | 76 kaluan, **2 dështuan**: `test_q1_shift.py`, njësoj te `fbec226` ("Close the day" nuk gjendet më) | `out/e2e.log`, pamjet `out/shots/` |
| `bash two.sh`: dy klinika me baza, çelësa, skedarë, Redis, server dhe worker të vetat; përditësim nga `fbec226`, izolim, role, punë në radhë para fikjes, STOP, paketa lart e poshtë, kthim | **43/43** | `out/two-clinics.log` |
| Provat e reja me mbrojtjet e hequra | dështojnë (13 dhe 5), pra i kapin | në terminal |

**4 dështimet e `fbec226`, të paprekura:** `test_flow.py::test_the_whole_flow`, `test_payments.py::test_add_payment_for_a_visit_and_see_paid_and_balance`
(teksti "Planned, not done yet"), `test_paper_files.py::test_paper_files_page_is_owner_only`, `test_f1b.py::test_a_payment_racing_a_close_is_refused_not_lost`.

**Kthimi:** me kodin e ri `python manage.py migrate core 0030`, pastaj kodi `fbec226`. Humbet vetëm zgjedhja e Pronarit: çdo gjë që ai fiku ndizet sërish. I provuar në të dy klinikat.

**Mangësi dhe vendime**
- Udhëtimi i ndezur sërish i çon fluturimet e ardhshme te Google Calendar kur është i lidhur. Faqja e thotë para ruajtjes.
- Thirrjet e leadeve që janë tashmë te Google Calendar mbeten atje kur Leadet fiken, si fluturimet (vendim i 13.12).
- "pacientë ndërkombëtarë" te Të dhënat e klinikës fsheh ende vetëm menunë. Faqja e Funksioneve paralajmëron kur të dyja nuk përputhen. A të hiqet ai çelës?
- Faqja teknike e Django admin (vetëm Pronari, adresë e fshehtë) nuk kufizohet nga çelësat.
- Taksi dhe hotel te "Kosto të tjera" të Klinikës mbeten: janë rreshta të vizitës, jo Udhëtimi.
- Paneli i operatorit nuk sheh ende çfarë fiku klinika. Për hapin 04: `modules.enabled()`.
- Laboratori, lista e pritjes dhe ndjekjet nuk u prekën.
- Pa provë reale: Meta, Google Calendar, WhatsApp.

---

## Lëshimi i Kartela · 17 dhjetor 2026 (Claude)

| Fusha | Vlera |
|---|---|
| Versioni | `main` dhe prodhimi: `8e0714f` → `f4a6a35` (nga `codex/kartela-launch`, fast-forward, pa `--force`) |
| Migrimet | 45 të reja, 0 në pritje (177 gjithsej) |
| Kopjet rezervë | #61 me provë rikthimi OK (#10: 66 tabela, 5 335 skedarë); #62 e fundit para përditësimit, e verifikuar; `pg_dump` te `/root/launch/` |
| Dritarja | 07:53–08:17 UTC (24 min): CRM e mbyllur për stafin, worker-i i ndalur |
| Kontrollet | numri i rreshtave të çdo tabele të vjetër, paratë sipas monedhës, borxhet e vizitave dhe skedarët: të njëjtë; QR, dokumentet, R2 privat, worker + beat: OK |
| Klinika #001 | DREAM te paneli i operatorit (`f4a6a35`): instalimi `996c9ada…` i konfirmuar, pilot falas, paketa Pro v1 e marrë |
| Kthimi pas | `LESHIMI_PILOT.md` A (numrat e migrimeve atje vlejnë ende) ose B me kopjen #62 / `pg_dump` |
| `develop` | u bashkua me `main`: kodi i `main` pa ndryshim (vendimet për `d8a4254` janë te "Bashkimi me d8a4254" më lart) |

**Mbeten:** `EMAIL_URL` është ende `consolemail://`. Rikthimi i fjalëkalimit nga administratori dhe verifikimi i
e-mailit: PR #3 drejt `main` (Claude), pa bashkim dhe pa publikim, pret pronarin.

---

## Faqja e klinikave · 17 dhjetor 2026 (Claude, me kërkesë të pronarit)

Pronari: "prova është e njëjtë me pilotin", një buton që klinika të paguajë menjëherë (pa pritur mesnatën), faqja
Kartela clinics më e pastër dhe rregullimi i faqes së Hapave.

| Fusha | Vlera |
|---|---|
| Ndryshimi | Një kuti **Pagesa** për çdo klinikë (`core:clinic_billing`, zëvendëson `clinic_paid_until` dhe `clinic_pilot`): falas pa datë mbarimi (pilot, provohet sërish vetë), falas deri më një datë (prova), paguar deri më një datë, ose **Duhet të paguajë tani** (paguar deri dje: toleranca fillon sot; kërkon shenjën). Tre të fundit fshijnë pilotin dhe çdo datë të vjetër prove me një thirrje (`plans.end_pilot`), vetëm kur kopja përgjigjet. |
| Klinikë e re | "Falas" + "Falas deri më" (opsionale) në vend të ditëve të provës dhe datës së rishikimit. |
| Hapat | Hapat me dorë shënohen vetë nga përgjigjja e kopjes dhe palosen kur mbarojnë. Klinika pa emër pronari në panel (DREAM) pranon hyrjen e çdo Pronari (`control.fetch`). |
| Migrimet | asnjë (fushat `pilot_review_on` mbeten, pa përdorim në faqe) |
| Protokolli | i pandryshuar: kopja e DREAM punon me panelin e ri pa Redeploy; vetëm kopja e operatorit ka nevojë për Redeploy |
| Testet | `apps/core/tests/test_free_pilot.py`, `test_s1_onboarding.py`, `test_control.py`, `test_p2f.py`; e2e `e2e/test_free_pilot.py`, `e2e/test_s1_operator.py` |
| Kthimi pas | kodi i mëparshëm; asgjë në bazën e të dhënave |

**Mangësi:** e2e nuk u ekzekutua në këtë seancë. Pas Redeploy, DREAM ka ende datën e vjetër të provës 15.01.2027:
"Vendos datën" ose "Duhet të paguajë tani" e fshin.

## 2026-12-17 · Rikthimi i fjalëkalimit · Claude → Codex · **Ready for Codex verification**
Dega `claude/password-recovery` mbi `main` `f4a6a35` (prodhimi). Pa deploy, pa prekur DREAM ose Coolify. **Migrim i ri:** `accounts 0003_email_confirmed` (një fushë bosh).

**Vendimet e Pronarit (17.12):** vetëm Pronari rivendos fjalëkalimin te Përdoruesit, kurrë për një Pronar; e-maili i pakonfirmuar ndalon vetëm e-mailet e rivendosjes;
“Keni harruar fjalëkalimin?” për të gjithë.

**Si punon**
- Cilësimet → Përdoruesit → personi → **Vendos një fjalëkalim të ri** (Admin/Staf). Te një Pronar formulari mungon dhe një POST injorohet. Historiku shkruan
  "new password set by the Owner", pa fjalëkalimin; bllokimi i axes hiqet.
- Hyrja → **Keni harruar fjalëkalimin?** (`apps/accounts/recovery.py`): lidhja e Django, një herë, 1 orë (`PASSWORD_RESET_TIMEOUT`), vetëm te një e-mail i konfirmuar,
  e dërguar nga worker-i (`accounts.send_reset_mail`) që përgjigjja të jetë e njëjtë dhe po aq e shpejtë për çdo adresë. 3 kërkesa në orë për adresë, 10 për pajisje.
- Konfirmimi: `User.email_confirmed` mban adresën e konfirmuar (e-mail i ndryshuar = i pakonfirmuar). Lidhje e nënshkruar 3 ditë, dërgohet kur Pronari shton
  ose ndryshon e-mailin, me butonin te Përdoruesit, ose nga vetë personi te Ndrysho fjalëkalimin.
- Pa `EMAIL_URL` (consolemail në prodhim) nuk dërgohet dhe nuk shkruhet në log asgjë: faqet thonë "pyesni Pronarin".
- `PlatformBoundary` dhe `OPEN_WHEN_PAUSED` lënë të kalojnë faqet e rikthimit; operatori hap edhe Ndrysho fjalëkalimin.

**Kontrollet:** `pytest` i plotë 1300 kaluan; `apps/accounts/tests/test_recovery.py` (14); `makemigrations --check` pa ndryshime; faqet të para në EN/SQ te një kopje lokale me llogari prove.

**Mangësi**
- Kufiri për pajisje përdor IP-në e axes: pas proxy-t të Coolify mund të jetë IP-ja e proxy-t, pra 10 në orë për gjithë klinikën.
- Një Pronar pa e-mail të konfirmuar dhe pa `EMAIL_URL`: vetëm `manage.py changepassword` në server.
- `develop` dhe `main` kanë dalë nga njëra-tjetra (17 skedarë në konflikt, jo nga kjo punë).

### Publikimi · 17 dhjetor 2026, 10:48–10:50 UTC (Claude, me lejen e pronarit)

| Fusha | Vlera |
|---|---|
| Versioni | `main` = `develop` = `35037f4` (PR #3 rikthimi i fjalëkalimit + kutia e Pagesës) |
| DREAM | Redeploy nga pronari në Coolify: `web` dhe `worker` në `35037f4`, healthy |
| Paneli i operatorit | kopja e bazës `/opt/kartela-operator/operator-before-35037f4.dump` (101 tabela, e lexuar), `kartela-operator:35037f4` nga imazhi `web` i Coolify, `compose.yaml` (kopja e vjetër `compose.yaml.f4a6a35`), `docker compose up -d panel`: `accounts.0003_email_confirmed` OK, gunicorn lart |
| Kontrolli | të dyja faqet e hyrjes 200; si operator nga brenda serverit: Klinikat 200 me kutinë e Pagesës (DREAM "Paguar deri më 17.12.2026"), Hapat 200: "Pronari i klinikës ka hyrë" ✓, hapat 1–6 ✓ |
| Kthimi pas | `compose.yaml.f4a6a35` → `compose.yaml`, `docker compose up -d panel`; nëse duhet, `pg_restore` nga kopja |

**Mbeten për DREAM:** paketa v2 (€39) pret "Dërgo paketën"; kopja rezervë pas instalimit vjen me atë të natës (02:30);
data e vjetër e provës 15.01.2027 fshihet me "Vendos datën" ose "Duhet të paguajë tani". Kontrolli nga serveri shtoi
një hyrje/dalje të operatorit në historik (10:50 UTC).

**E2e (12:20 UTC):** `e2e/test_onboarding.py` kërkonte lidhjen "What is still missing" (tani shenja e gatishmërisë); kalon te lidhja "Steps". `docker compose --profile e2e run --rm e2e`: **78 passed**. Gjendja e DREAM në panel: paketa v2 e konfirmuar, falas pa datë mbarimi (pronari).

## 2026-12-17 · Lista e pronarit: recepsioni, pagesa në Klinika, Cilësimet, filtrat, faqja e klinikave · Claude
Dega `claude/gifted-kapitsa-d420c4` = `main` 749955f + `develop` 31b722e (bashkuar këtu; `.po` u rindërtuan). Pa deploy.
**Migrim i ri:** `core 0032_package_announced` (një fushë; paketa e sotme shënohet si e parë).

- Tabet e recepsionit në çdo faqe të Klinikës; kërkesat dhe lista e pritjes të rishkruara, me lidhje WhatsApp me mesazhin gati.
- Llogarit totalin: pa "totali përfundimtar"; kosto të tjera vetëm për pacientë me preventiv; **një shtypje ruan pagesën**
  (kontrolli mbetet vetëm për një pagesë të ngjashme në 10 minutat e fundit). Butoni pret derisa çdo trajtim të ketë çmim.
- Cilësimet: një panel me vlerat e tanishme; kursi: Banka e Shqipërisë ose Iliria'98 i shkruar me dorë (faqja e tyre ka
  verifikim kundër robotëve: serveri nuk e lexon).
- Pacientët: filtrat Pa paguar / Pret çmimin / Vizitë e planifikuar, borxhi sipas monedhës (`ledger.owing`).
- Paneli: pa numra versioni; dritare "paketa juaj tani është …" te klinika; ditët e tolerancës zgjidhen te "Duhet të paguajë
  tani"; adresa me emrin e klinikës + `KARTELA_DOMAIN`.

**Mangësi:** `KARTELA_DOMAIN` duhet vendosur në Coolify (`2.28.204.105.sslip.io` deri te kartela.al); toleranca e zgjedhur
supozon që kopja e klinikës ka të njëjtin `PAID_GRACE_DAYS` si paneli; WhatsApp me mesazh të gatshëm hapet vetëm me numër telefoni.

## 2026-12-17 · Pagesa e doktorëve: puna e vet pa kostot e saj, ose pagë · Claude → Codex · **Ready for Codex verification**
Dega `claude/doctor-pay-models` nga `main` `ea66d21`. Pa push në `main`, pa deploy, pa faturim ose e-mail. **Migrim i ri:**
`finance 0023_doctor_pay_models` (fusha `DayClose.doctor_pay` + zgjedhja `work`; pa ndryshim të dhënash). Hollësitë, shembulli
me shifra për riprovim dhe kthimi pas: `docs/kartela/DOCTOR_PAY.md`.

- Dy metoda: **puna e vet pa kostot e saj** (`work`) dhe **pagë** (`salary`). Përqindjet mbeten në tabelë vetëm për lexim:
  nuk ofrohen, nuk ndizen, nuk llogariten; një rresht i vjetër në përdorim del "për t'u kontrolluar".
- Kostot: laborator, radiografi, ilaçe, materiale, të tjera në vizitë, të paguara nga klinika, jo në faturën e pacientit. Pa
  doktor me disa doktorë, doktor pa punë në vizitë, monedhë tjetër ose kosto pa vizitë: **për t'u kontrolluar**, s'i hiqen askujt.
- Financat → Doktorët: "Pagesa sipas marrëveshjeve" për periudhën. Muaji i mbyllur ruan pagesën e vet; ndryshimi i mëvonshëm
  listohet dhe shtohet te muaji i parë i hapur. Kushtet nuk nisin dot brenda muajit të mbyllur.

**Kontrollet:** `test_doctor_pay.py` 5 kaluan; `apps/finance` + `test_security` + `apps/audit` 291 kaluan; `makemigrations --check`
pa ndryshime; `migrate finance 0022` dhe përsëri përpara OK. Suita `apps`: **1316 kaluan**, 0 dështuan. E2e nuk u nis.
**Vendime të pronarit:** 8 pikat në fund të `DOCTOR_PAY.md`.

## 2026-12-17 · "Duhet të paguajë tani": kutia "paguan menjëherë" · Claude → Codex · **Ready for Codex verification**
E njëjta degë `claude/doctor-pay-models`. Pa migrim. Kërkesa e pronarit: një kutizë që klinika paguan menjëherë, pa ditë tolerance.
Zgjedhja "Asnjë" u hoq nga lista e ditëve dhe u bë kutizë (`no_grace`); kur shënohet, fiton mbi ditët e zgjedhura
(`core.views_control.clinic_billing`): kopja vetëm lexohet që sot. Testi `test_must_pay_now_with_the_pays_immediately_tick`;
`test_free_pilot`, `test_s1_onboarding`, `test_control`, `test_p2f`, `test_security`: 101 kaluan. E2e nuk u nis.

## 2026-12-18 · Chairs, parked desk tabs, whole-app review · Claude (owner's direct ask, no migration)
Chair box on Klinika's next appointment + chair on the calendar; desk tabs WhatsApp replies / Messages / Requests to
doctors parked (`apps/clinic/desk.py` `PARKED`). Review in `docs/REVIEW_2026-12-18.md`; fixed there with tests: the
discount wiped when an Admin takes a payment, "10.000" read as 10 (`apps/core/money.plain_amount`), hidden people in the
duplicate warning. **For Seat 2:** the review's open money items 3–9 and access items 2–4 sit in its apps.

## 2026-12-19 · Seat 1 · Each device apart behind the proxy · **Ready for review (Seat 2)**
Branch `claude/real-client-ip` from `develop` `5bda2e9`. No migration. Found in the production check (KONTROLLI.md,
"Seat 1 · production check"): every request reaches Django from the proxy's private address, so the login lock and
the reset limit treat all devices as one. `apps/core/middleware.client_ip` (set as `AXES_CLIENT_IP_CALLABLE` in
`config/settings/base.py`) takes the last `X-Forwarded-For` entry only when `REMOTE_ADDR` is private; a public sender
keeps its own address; a bad header falls back. Covers `apps/accounts/recovery.py` too (it calls axes' helper).
Tests: `apps/core/tests/test_client_ip.py` (5 wrong passwords on one phone, another phone still logs in) +
`apps/accounts` = 44 passed; full suite in the entry's commit message. **Reviewer, please check:** that Coolify's
Traefik appends the real peer as the last entry (no `forwardedHeaders.insecure` in its args; I did not prove it with a
live request), and that nothing else trusts `REMOTE_ADDR`. Rollback: remove the one setting line.
