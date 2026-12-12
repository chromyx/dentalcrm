# Klinika v2 — punë sot, çmimi më vonë (APROVUAR nga pronari 2026-12-12: të 5 propozimet)

Kërkesa (2026-12-12, nga ChatGPT Pro, e sjellë nga pronari): të ndahet **regjistrimi klinik** nga **llogaritja e
parave**. Doktori shënon sot çfarë bëri, totali dhe pagesa vijnë më vonë nga kartela e pacientit.
**Asgjë nuk ndërtohet para se pronari t'i përgjigjet pyetjeve në fund.**

## 1. Si është sot (çfarë përplaset)

| Kërkesa | Sot në kod | Përplasja |
|---|---|---|
| Vetëm emri i detyrueshëm | `RegisterForm`: emri i detyrueshëm, mbiemri/telefoni jo | ✅ tashmë kështu |
| Çmimet opsionale | `clinic.forms.treatment_rows`: çdo rresht pa çmim refuzohet, përveç kur është nga lista (atëherë merr çmimin e listës në heshtje) | duhet ndryshuar |
| Pa çmim ≠ 0 | `VisitItem.unit_price` nuk mund të jetë bosh (default 0) | duhet fushë e re |
| Ruaj pa pagesë / pa faturë | `clinic.services.register` krijon gjithmonë **Receipt** (një për vizitë, `OneToOne`) | fatura vetëm kur totali konfirmohet |
| Gjendja financiare e vizitës | nuk ekziston; `Visit.status` = Projected/Booked/Done (klinike) | fushë e re, e pavarur |
| EUR dhe ALL veç e veç | Kartela e pacientit (`finance.services.money/price`) i kthen të gjitha në **euro** | ndryshim te skeda Paratë |
| Pagesë e borxheve me shpërndarje | `Payment` ka tashmë `visit` → një pagesë për çdo vizitë | ✅ pa model të ri |
| Total i rënë dakord me 2 doktorë | `work_split` ndan sipas çmimit të çdo rreshti | duhet ndarje e shkruar me dorë |
| Vizitat nga preventivi | `Visit.share` (gjysmë e preventivit) pa rreshta | mbeten si janë (konsiderohen "me çmim") |

## 2. Modeli i të dhënave (shtesa, asgjë nuk fshihet)

- `VisitItem.unit_price` → **lejon bosh** (`null` = pa çmim; `0` = falas, vetëm me konfirmim).
- `Visit.pricing` (e re): `awaiting` (pret çmimin) · `confirmed` (totali i konfirmuar) · `free` (falas, me konfirmim).
- `Visit.agreed_total` (e re, bosh): metoda B, një total për gjithë vizitën pa çmim për çdo rresht.
- `Visit.discount` (ekziston) mbetet; "Totali përfundimtar" e llogarit si sot.
- `Visit.priced_at` / `priced_by` (e re): kur dhe kush e konfirmoi totalin (edhe në Historik).
- `VisitDoctorShare` (model i ri, i vogël): `visit`, `doctor`, `amount`. Vetëm kur totali është i rënë dakord
  (metoda B) **dhe** punuan më shumë se një doktor: shuma e pjesëve = totali i trajtimeve (pa taksi/hotel).
- **Gjendja financiare llogaritet, nuk ruhet:** Pret çmimin → Pa paguar → Paguar pjesërisht → Paguar → Falas.
- Pagesat mbeten `Payment` (një për vizitë). "Paguaj borxhin" krijon disa `Payment`, një për çdo vizitë të zgjedhur.
- Të gjitha regjistrohen te `audit.recorder` (çmimi, zbritja, totali, pagesat).

## 3. Rrjedha e ekraneve (telefon së pari)

1. **Klinika → + Pacient i ri:** emri (i vetmi i detyrueshëm), mbiemri, telefoni, alergjitë.
   Butonat: **Ruaj pacientin** · **Ruaj dhe fillo vizitën**.
2. **Vizita:** doktori, trajtimet (dhëmbët, sasia, "bërë nga"), çmimi **opsional** (çmimi i listës del i zbehtë
   si sugjerim + një buton "Plotëso nga lista"), shënimi klinik, fotot, takimi tjetër, kujtesa.
   Butonat: **Ruaj vizitën** (pa faturë, pa pagesë) · **Ruaj dhe merr pagesën** (hap hapin 3).
3. **Llogarit totalin** (nga vizita ose nga kartela e pacientit):
   A) çmim për çdo trajtim, ose B) një total i vetëm për vizitën;
   shpenzime të tjera (taksi, ushqim, hotel, tjetër); nëntotali, zbritja / totali përfundimtar;
   me 2+ doktorë në metodën B: sa i takon secilit; pagesa: e plotë / pjesërisht / më vonë (me datë).
   Butonat: **Konfirmo totalin** (pa pagesë) · **Konfirmo dhe merr pagesën** → fatura.
4. **Kartela e pacientit → Vizitat** (më të rejat lart): data, doktori, trajtimet dhe dhëmbët, shënimi, gjendja
   financiare me ngjyrë, totali / paguar / mbetet; butonat **Llogarit totalin**, **Merr pagesë**, **Fatura**,
   **+ Vizitë e re**. Lart një shirit: *Totali i konfirmuar · Paguar · Mbetet · N vizita presin çmimin*,
   **lekë dhe euro në rreshta të veçantë**.
5. **Paguaj borxhin** (nga kartela): shuma, mënyra, dhe sa shkon te çdo vizitë e papaguar (plotësohet vetë nga më
   e vjetra, por ndryshohet me dorë); nuk lejon më shumë se borxhi i asaj vizite.

## 4. Rregullat e parave

- Vetëm `Decimal`; lekë të plota, euro me 2 shifra pas presjes; asnjë total ose zbritje negative.
- Pagesa më e madhe se ç'mbetet në vizitë refuzohet (sot: tashmë për Klinikën).
- Ndërrimi i monedhës nuk e konverton asgjë vetë: pas ndërrimit, çmimet e shkruara pastrohen ose kërkohet konfirmim.
- Vizita **pa çmim nuk numërohet kurrë** si e ardhur, borxh, e paguar apo falas.
- Shpenzimet e tjera nuk janë kurrë fitim i doktorit; fitimi i doktorit vjen vetëm nga pagesat e bëra, sipas
  rreshtave (metoda A) ose sipas `VisitDoctorShare` (metoda B). Rregulla e "% për pacientin e doktorit tjetër" mbetet.

## 5. Të dhënat e vjetra (migrimi)

- Çdo vizitë ekzistuese me rreshta ose me preventiv merr `pricing = confirmed`, me datën e saj. Kështu **asnjë shifër
  e Financave, e borxheve apo e doktorëve nuk ndryshon** pas migrimit.
- Vizitat e vjetra me total 0 **nuk** bëhen "falas" vetë: mbeten "të konfirmuara" si sot, dhe Cilësimet tregojnë një
  listë "Vizita me 0 për t'u parë" ku pronari zgjedh: Falas ose Shto çmimin.
- Faturat ekzistuese, numrat K2026-…, pagesat, preventivat dhe historiku nuk preken. Asnjë vizitë/faturë e dyfishtë:
  fatura krijohet vetëm një herë, në konfirmimin e parë të totalit.

## 6. Hapat (secili me teste, i dorëzuar veç e veç)

1. ✅ 2026-12-12 Modeli + migrimi + gjendja financiare (pa ndryshim në ekran); testet e të dhënave të vjetra.
2. ✅ 2026-12-12 Klinika: pacient vetëm me emër, vizitë pa çmime, dy butonat.
3. ✅ 2026-12-12 Ekrani "Llogarit totalin" (A/B, shpenzime, zbritje, pagesë e plotë/pjesërisht/më vonë, fatura).
4. ✅ 2026-12-12 Kartela e pacientit: vizitat, shiriti i parave në lekë dhe euro veç e veç.
5. ✅ 2026-12-12 "Paguaj borxhin" me shpërndarje te vizitat (`d4291a7`).
6. Ndarja e totalit të rënë dakord mes doktorëve + Financat → Doktorët.
Testet: vetëm emri, vizitë pa çmim, çmim më vonë, total i rënë dakord, falas, pagesë pjesërisht, 2 doktorë,
shpenzime, rrumbullakimi i lekëve/euros, të dhënat e vjetra, historiku. Shqip / anglisht / italisht.

## 7. Pyetjet për pronarin (përgjigju para se të nisim)

1. Kur doktori i shkruan **të gjitha** çmimet te vizita, a konfirmohet totali vetë? *(Propozim: po.)*
2. Çmimi i listës: vetëm sugjerim i zbehtë + butoni "Plotëso nga lista"? *(Propozim: po.)*
3. Vizitat e vjetra me 0: lista për t'i parë një nga një? *(Propozim: po.)*
4. Fatura krijohet kur konfirmohet totali (edhe pa pagesë, si faturë me "Mbetet"), apo vetëm kur paguan? *(Propozim:
   kur konfirmohet.)*
5. Kush mund të konfirmojë totalin dhe të marrë pagesë: edhe recepsioni (Staff), apo vetëm Admin? *(Propozim: të
   gjithë, si sot; vetëm Admin mund ta ndryshojë një total të konfirmuar.)*
