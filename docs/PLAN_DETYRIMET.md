# Financat → Paratë e mia → Detyrimet (F3 te `docs/kartela/ROADMAP.md`; vendimi i pronarit më poshtë)

Kërkesa e pronarit (2026-12-12): çdo doktor të shohë menjëherë **kush më detyrohet** (pacientë, doktorë, klinika),
**kujt i detyrohem**, dhe **neton**, veç për **lekë** dhe **euro**, me butonin **Likujdo** në çdo rresht.
**Asgjë nuk ndërtohet para aprovimit.** Varet nga Klinika v2 (`PLAN_KLINIKA_V2.md`): pa "çmim të konfirmuar" nuk
ka borxh pacienti të besueshëm, prandaj Detyrimet ndërtohen **pas** hapave 1–3 të Klinika v2.

## 0. Vendimi i pronarit (2026-12-12)

- Doktori **deklaron vetëm çfarë u detyrohet të tjerëve** (jo "më detyrohet").
- Pagesën mes doktorëve e **konfirmon marrësi ose Owner**; raportimi në pritje nuk ul detyrimin; vetëm një konfirmim prek bilancin.
- **Klinika si palë shfaqet më vete** ("Klinika më detyrohet").
- Modelet e pagesës së doktorëve zgjidhen me **checkbox te Cilësimet** (F2, Codex).
- Kompensimi pa lëvizje parash kërkon vendim të veçantë (pyetja 4 mbetet e hapur).
- Ndërtohet në fazën F3 (Claude), pas P1, P2, F1, L1, F2 sipas ROADMAP.

## 1. Si është sot (e lexuar nga kodi)

| Pjesa | Ku | Si punon |
|---|---|---|
| Fitimi i doktorit | `finance.services.doctors_money` | vetëm nga **pagesat e bëra** nga pacientët; një pagesë në vizitë me 2 doktorë ndahet sipas çmimit të trajtimeve të secilit (`work_split`); taksi/hotel nuk numërohen |
| "% për pacientin e doktorit tjetër" | `Person.referral_pct` | doktori që punon te pacienti i doktorit tjetër (doktori i vizitës së parë) i detyrohet atij këtë % të asaj që pagoi pacienti për atë punë — **llogaritet vetë**, nuk ruhet si rresht |
| Pagesat te doktorët | `finance.DoctorPayout` | `from_doctor` bosh = klinika i pagoi doktorit; `from_doctor` = një doktor i pagoi tjetrit (shlyen borxhin e tij) |
| Neti mes doktorëve | `doctors_money` → `owing` | A→B dhe B→A zbriten, për çdo monedhë veç e veç |
| Faqja e doktorit | `finance:mine` (pas kodit, 15 min) + PDF `finance:mine_pdf` | fitimi, pagesat, borxhet mes doktorëve |
| Borxhi i pacientit | `finance.services.money` | i gjithë pacienti, **i kthyer në euro**, pa ndarje sipas doktorit |

## 2. Logjika financiare e propozuar

Tre lloje parash, të mos përzihen kurrë:

1. **Fituar (e ardhur e doktorit)** = pjesa e doktorit nga pagesat e bëra. Kjo e mban klinika derisa t'ia japë.
   → rreshti **"Klinika më detyrohet"** = fituar − ç'më ka paguar klinika. *(Kërkesa nuk e përmend, por është
   detyrimi më i madh i çdo doktori; propozoj ta tregojmë.)*
2. **Pritet nga pacientët (jo e fituar ende)** = pjesa e doktorit nga ç'mbetet pa paguar në vizita me **total të
   konfirmuar**. Vizitat që presin çmimin nuk numërohen. Kjo bëhet "fituar" vetëm kur pacienti paguan.
3. **Mes doktorëve** = (a) **automatike**: % e pacientit të doktorit tjetër (si sot); (b) **me dorë**: detyrim i ri
   i shkruar (doktori, drejtimi, shuma, monedha, data, arsyeja, shënim). Neti për çdo palë doktorësh dhe monedhë:
   *10.000 Lek më detyrohet − 7.000 Lek i detyrohem = 3.000 Lek për të likuiduar.*

Borxhet e brendshme mes doktorëve **nuk janë kurrë e ardhur apo shpenzim i klinikës** (sot tashmë jo: Financat e
klinikës nuk e lexojnë `DoctorPayout` mes doktorësh). Asnjë shifër nuk numërohet dy herë: pagesa e pacientit
regjistrohet një herë (`Payment`) dhe prej saj llogariten vizita, borxhi i pacientit, fitimi dhe referimi.

## 3. Modeli i të dhënave (shtesa, asgjë nuk fshihet)

- **`DoctorObligation` (i ri)** — vetëm detyrimet me dorë: `from_doctor`, `to_doctor`, `amount`, `currency`, `date`,
  `reason`, `note`, `created_by`. Referimet automatike mbeten të llogaritura (nuk kopjohen në tabelë → nuk dyfishohen).
- **`DoctorPayout` (ekziston) merr:** `method` (kesh/bankë/tjetër), `status` (*raportuar* nga paguesi → *konfirmuar*
  nga marrësi; Owner mund ta konfirmojë/rregullojë të dyja anët), `reverses` (lidhje te pagesa që anulohet: anulimi
  është rresht i ri negativ, kurrë fshirje), `request_key` (kundër klikimit dy herë).
  Vetëm pagesat **të konfirmuara** e ulin detyrimin; të raportuarat shfaqen "në pritje të konfirmimit".
- **Pagesa e pacientit:** `Payment` (ekziston), me shpërndarje te vizitat sipas Klinika v2 hapi 5.
- **Shpërndarja e një likuidimi te detyrimet e vjetra:** e llogaritur, jo e ruajtur — nga më i vjetri te më i riu
  (FIFO). Kështu "origjinali / likuiduar / mbetet" del për çdo detyrim pa rrezik mospërputhjeje.
- Gjithçka te `audit.recorder`; `Decimal`, lekë të plota, euro 2 shifra; asnjë shumë negative; likuidimi nuk
  lejohet mbi atë që mbetet; dy klikime njëkohësisht → një pagesë (`select_for_update` mbi palën e doktorëve + `request_key`).

## 4. Pamja (telefon së pari)

```
┌ Paratë e mia · Dr. Eda ─────────────────────────┐
│ [Të gjitha] [Më detyrohen] [Detyrohem] [Të likuiduara]
│ Filtër: pacient ▾  doktor ▾  periudha ▾  Lek|€  □ vonuar
│
│  NETO           Lek            €
│  Më detyrohen   +86.000 🟢     +420 🟢
│  Detyrohem      −12.000 🔴        0
│  Neto           +74.000        +420
│
│ ▸ Klinika më detyrohet        52.000 Lek 🟢  [Likujdo]*
│ ▾ Pacientët (pritet, jo e fituar)  31.000 Lek 🟢
│     Arta Hoxha · 10.12 · Kurorë 11,21
│       origjinali 50.000 · paguar 40.000 · mbetet 10.000
│       pjesa ime 10.000 · afati 20.12 · vonuar 3 ditë
│       [Hap kartelën] [Merr pagesë] [Historiku]
│ ▾ Dr. Gelda më detyrohet       3.000 Lek 🟢 (neto)
│     referim automatik 10% · 4 pacientë   10.000
│     detyrim me dorë · 01.12 · "material"  −7.000
│     [Likujdo 3.000 Lek]  ⏳ 1 pagesë pret konfirmim
│ ▸ I detyrohem Dr. Bisera      12.000 Lek 🔴 [Likujdo]
└─────────────────────────────────────────────────┘
 Likujdo: mbetet 3.000 Lek · shuma [3.000] · data [sot]
          mënyra (Kesh|Bankë|Tjetër) · shënim  [Ruaj]
```
*"Klinika më detyrohet" e likujdon vetëm Admin/Owner (pagesa e klinikës te doktori, si sot).

Ngjyrat: jeshile = më detyrohen, e kuqe = detyrohem, gri = e likuiduar; çdo shumë me fjalë, jo vetëm me ngjyrë.
Pacientë të ndarë mes doktorëve: tregohet vetëm pjesa e këtij doktori.

## 5. Kush sheh çfarë

- **Doktori** (pas kodit të vet, si sot): vetëm detyrimet e veta; pacientët vetëm me emër, datë, trajtim dhe shumat e
  tij — jo gjithë kartelën financiare. "Hap kartelën" vetëm nëse roli i tij e lejon sot.
- **Owner:** çdo doktor, borxhet e pacientëve, totalet e klinikës, konfirmimi/rregullimi i të dy anëve.
- **Admin:** si sot te Financat → Doktorët (pa ndryshim lejesh pa vendimin e pronarit).

## 6. Përplasjet dhe vendimet që duhen

1. **Klinika si palë:** propozoj rreshtin "Klinika më detyrohet". *(Po/Jo?)*
2. **Raportim → konfirmim:** pagesa mes doktorëve ul borxhin vetëm pas konfirmimit të marrësit (ose Owner).
   Sot ul menjëherë. Pagesat ekzistuese shënohen **të konfirmuara** në migrim. *(Dakord?)*
3. **Detyrimet me dorë:** kush i krijon? Propozim: çdo doktor për veten (si "i detyrohem X"), ose Owner për të gjithë;
   një detyrim "më detyrohet" i krijuar nga doktori kërkon konfirmimin e doktorit tjetër. *(Dakord?)*
4. **Neti automatik:** neti tregohet gjithmonë, por likuidimi bëhet me një pagesë reale (asnjë "kompensim" pa para)
   — ose lejojmë "Kompenso" që i mbyll të dyja anët pa para, me shënim në histori? *(Zgjidh një.)*
5. **Afati dhe vonesa e pacientit:** afati = "paguan pjesën tjetër deri më" i faturës; pa afat = nuk quhet i vonuar.

## 7. Hapat (pas Klinika v2 hapat 1–3)

1. Modeli (`DoctorObligation`, fushat e `DoctorPayout`) + migrimi (pagesat e vjetra = të konfirmuara) + llogaritja në
   `finance.services` me teste (neti, FIFO, monedhat, pa dyfishime).
2. Faqja Detyrimet te `finance:mine` dhe pamja e Owner-it te Financat → Doktorët (skedat, filtrat, rreshtat që hapen).
3. Likujdo / raporto / konfirmo / anulo, me histori dhe audit; pagesa e pacientit nga rreshti (Klinika v2 hapi 5).
4. EN/IT/SQ, telefon 390 px dhe kompjuter 1280 px, PDF-ja mujore e doktorit me detyrimet.
