# Kartela | Regjistri i dorëzimit (kush ka radhën e shkrimit)

Rregull: vetëm një AI shkruan në repo në një kohë (`docs/kartela/ROADMAP.md`). Kush merr radhën lexon fillimisht
këtë skedar, `CLAUDE.md` dhe dorëzimin e fundit më poshtë.

**Radha e shkrimit tani: Codex — P1 në shqyrtim.** Claude kontrollon pa shkrim. P2 fillon pas
shqyrtimit, bashkimit të miratuar dhe kalimit të radhës. Shih hyrjen P1 në fund.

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
