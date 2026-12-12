# Kartela | Regjistri i dorëzimit (kush ka radhën e shkrimit)

Rregull: vetëm një AI shkruan në repo në një kohë (`docs/kartela/ROADMAP.md`). Kush merr radhën lexon fillimisht
këtë skedar, `CLAUDE.md` dhe dorëzimin e fundit më poshtë.

**Radha e shkrimit i kthehet Codex pas P2c (Claude, 12 dhjetor 2026). Codex ekzekuton provat dhe kontrollon.**
PR #2 u bashkua në develop (955e45d). P2a dhe P2b janë të verifikuara në chatgpt/p2-clinic-packages (5402940);
P2c është mbi to, ende pa commit (Claude nuk bën git). Pa publikim, pa prodhim dhe pa të dhëna reale.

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
