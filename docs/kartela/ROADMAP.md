# Kartela | Plani i përbashkët i zhvillimit

**Objektivi i përbashkët** — Një produkt i vetëm për klinikat dentare. Pronari i platformës hap dhe administron klinika të izoluara nga paneli. Çdo klinikë zgjedh si punon dhe si paguan doktorët. Të gjitha shumat mund të verifikohen nga pacienti deri te arka dhe likuidimi. DREAM është klienti pilot 001. Në dorëzim pronarit i mbeten prova e pranimit, pilotimi dhe marketingu.

## Si punojmë

- Baza e planifikimit është përfundimi i gjashtë hapave të Klinika V2. Vetëm prova e shënuar në regjistrin e dorëzimit e bën një hap të verifikuar.
- Një AI shkruan në repo në një kohë. Tjetri lexon, riprodhon probleme në kopje prove, harton skenarë ose përgatit propozimin jashtë repos. Claude përfundon punën aktuale. Radha tjetër e shkrimit i takon panelit të developer-it.
- Codex punon në degë chatgpt/* nga develop i përditësuar dhe hap PR. Claude shqyrton dhe bashkon. Kur Claude shkruan, Codex kontrollon ndryshimin real dhe testet. Autori korrigjon, kontrolluesi riprovon. Asnjë ndryshim i drejtpërdrejtë në prodhim.
- Në kalimin e radhës shënojmë ID, autorin, SHA bazë/finale, skedarët, testet dhe rezultatin, vendimet e hapura, migrimin dhe kthimin pas. Kontrollo punën e pabashkuar para ndërrimit. Problemet që cenojnë historikun, izolimin ose paratë bllokojnë publikimin.
- Për çdo ndryshim vlejnë CLAUDE.md, testet në mjedis të izoluar, historiku i ndryshimeve, dokumentet private dhe EN/IT/SQ. Vetëm të dhëna sintetike në prova. Ruaj provat pa të dhëna pacientësh ose sekrete.

## Radha e punës

| ID dhe prioriteti | Kush ndërton | Kush verifikon | Kushti i përfundimit |
|---|---|---|---|
| K0 · Klinika V2, në punë | Claude | Codex | Pacient vetëm me emër me ose pa vizitë. Takimi, vizita, trajtimi dhe pagesa kanë identitete të ndara. Pa çmim nuk prodhon faturë, borxh apo fitim. Konfirmimi me rreshta ose total të dakordësuar, falas e qëllimshme, dy doktorë, kartela dhe ndarja e një pagese në disa vizita funksionojnë bashkë. |
| P1 · Paneli i developer-it, prioriteti i parë pas K0 | Codex | Claude | Identitet platforme më vete. Pronari i DREAM nuk bëhet operator automatikisht. Inventari tregon klientin, planin, afatin, gjendjen, versionin, backup-in e fundit dhe konfigurimin në pritje ose të aplikuar. Asnjë kartelë apo financë klinike në panel. |
| P2 · Paketat dhe krijimi i klinikës | Claude | Codex | Krijo dy kopje prove, zgjidh planin që në fillim, provo një modul shtesë, rikthe standardin, ndrysho planin, provo pezullimin dhe riaktivizimin pa humbje të dhënash. |
| F1 · Burimi i përbashkët financiar | Claude | Codex | Pagesat e ndara, parapagimet, kreditë, kthimet, korrigjimet, pagesat në të njëjtën kohë dhe mbyllja ditore rakordohen me kartelën dhe raportet. |
| L1 · Kostot e klinikës | Codex | Claude | Nga vizita ose Financat shtohet një kosto me kategori dhe shumë. Fatura e furnitorit rakordon kostot ekzistuese. |
| F2 · Cilësimet e pagesës së doktorëve | Codex | Claude | Vetëm modelet e zgjedhura janë të dukshme. Provo secilin më vete, ndryshim kushtesh, kthim dhe periudhë të mbyllur. |
| F3 · Detyrimet | Claude | Codex | Sipas miratimit të pronarit, pacienti, klinika dhe doktorët dallohen si palë. Raportimi, konfirmimi, likuidimi i pjesshëm, anulimi dhe historiku rakordohen në të dyja anët. |
| K1 · Rasti klinik i plotë | Claude | Codex | Një pacient, shumë vizita. Plan trajtimi opsional me faza të propozuara, pranuara dhe realizuara. Asnjë faturim i dyfishtë. Provo importin, dublikatat, bashkimin me histori, dokumentet dhe kalendarin. |
| L2 · Nga skaneri te vizita | Claude | Codex | Me një PDF prove, kartela e saktë merr grafinë privatisht. Doktori hap kartelën nga radha dhe plotëson vizitën. Emrat e dyfishtë kalojnë në shqyrtim. |
| N1 · Kujtesa WhatsApp dhe SMS | Codex | Claude | Në simulim një takim dërgon vetëm një kujtesë për afat. Respektohen kanali, pëlqimi, ndryshimi i orarit dhe anulimi. |
| Q1 · Kontrolli para ridizenjimit | Codex | Claude | Verifikohen të gjitha hyrjet e programeve, llogaritjet, migrimet, rikthimi i backup-it dhe skenarët e tabelës së provave. Defektet riprodhohen dhe ritestohen. |
| U1 · Rrjedhat dhe pamja | Codex | Claude | Prototip sipas roleve, pastaj zbatim. Testim me telefon dhe kompjuter për secilën paketë. Ruajtja e punës funksionon edhe pas gabimit. |
| R1 · Kandidati për pilotim | Claude | Codex | Version i fiksuar, konfigurim i përsëritshëm, raport testesh, rikthim i provuar dhe udhëzues për pronarin. Publikimi bëhet me miratim. |

**Puna paralele pa konflikt.** Gjatë K0, Codex përgatit panelin dhe provat. Gjatë P1, Claude verifikon varësitë e moduleve. Gjatë P2 dhe F1, Codex përgatit rastet financiare. Gjatë F2, Claude përgatit migrimin e Detyrimeve. Gjatë F3 dhe K1, Codex harton rrjedhat reale. Q1 mbyllet përpara U1.

## P1–P2 | Paneli që përdor developer-i

Zgjero kontrollin aktual te `apps/core/control.py`, `views_control.py`, `subscription.py` dhe komandën `new_clinic`. Ruaj kopjet e izoluara. Së pari provo një operator të veçuar në mjedis prove dhe kalimin e administrimit nga DREAM. Shmang krijimin e një paneli të dytë me të njëjtat funksione.

1. **Klinikë e re** → emër, identifikues, domain, administrator, kontakt, gjuhë, valutë, plan, provë, çmim dhe module. Trego çfarë është automatike dhe çfarë bëhet ende me dorë. Provo rinisjen pas dështimit pa krijuar dy klinika.
2. **Klinika €39/muaj** → pacientë, vizita, kartelë dentare, kalendar, financa, doktorë, dokumente, kujtesa, përdorues dhe backup. **Pro €79/muaj** → shton Leads, ndjekje, preventivë, Meta, fushata, analiza, udhëtime, hotele, transferta dhe koordinim ndërkombëtar. Mbaj në përputhje emrin tregtar të faqes me emrin e planit në panel.
3. **Modulet** → trashëgo planin, aktivizo ose çaktivizo posaçërisht. Shfaq çmimin dhe varësitë para ruajtjes. Shembull prove, Klinika + Preventiva €49 me çmim manual. Preventiva punon pa Leads. Asnjë pagesë shtesë automatike.
4. **Zbatimi** → plani lejon funksionin, roli kufizon veprimin dhe klinika kufizon të dhënat. Kontrollo menutë, formularët, URL-të, eksportet, raportet, integrimet, njoftimet, detyrat e programuara dhe ato tashmë në radhë. Ulja e planit ruan historikun. Rikthimi i modulit nuk dyfishon sinkronizimin.
5. **Besueshmëria** → version i kërkuar dhe version i pranuar, përpjekje të përsëritshme pa dublikim, gjendje e fundit e verifikuar gjatë ndërprerjes, audit dhe sinjalizim kur konfigurimi nuk aplikohet. Afati i provës, pagesa, periudha e tolerancës dhe pezullimi janë të dallueshme.
6. **DREAM** → Pilot 001, Pro, €0, të gjitha modulet ekzistuese aktive. Pa rregulla të shkruara posaçërisht për emrin DREAM. Krahaso të dhënat përpara dhe pas. Pa ndërhyrje në instalimin real për këtë provë.

## F1–F3 | Paratë e klinikës dhe doktorëve

Përdor modelet ekzistuese të pagesave dhe rakordimit. Një ngjarje financiare regjistrohet vetëm një herë. Shfaq detyrimin e pacientit, arkëtimin real, kreditin e papërdorur dhe fitimin e doktorit veçmas. Para migrimit krahaso totalet historike sipas klinikës, valutës dhe doktorit. Çdo diferencë kërkon shpjegim.

**Cilësimet → Doktorët → Mënyrat e pagesës**. Pronari shënon vetëm opsionet që përdor klinika. Pa ndryshim zgjedhjesh ruhet sjellja ekzistuese.

- [ ] Përqindje e punës së arkëtuar
- [ ] Pagë fikse për periudhën
- [ ] Pagë fikse dhe përqindje
- [ ] 100% e punës së vet të arkëtuar
- [ ] Referim mes doktorëve, i kombinueshëm sipas politikës së klinikës

Për çdo doktor zgjidhet vetëm një metodë bazë për të njëjtën periudhë. Referimi është rregull shtesë. Shfaq vetëm parametrat përkatës, datën e fillimit, valutën, përqindjen dhe trajtimin e zbritjeve e laboratorit. Jep shembull me shifra para konfirmimit. Fiksja regjistrohet vetëm një herë për periudhë. Përjashto taksinë, hotelin dhe ushqimin nga puna klinike. Ndarja mes doktorëve vjen para formulës së pagesës. Kushtet e vjetra ruhen edhe kur opsioni çaktivizohet. Përcakto politikën për pagesat e vonuara dhe rimbursimet para aktivizimit.

**Vendim i miratuar për F3.** Doktori deklaron vetëm çfarë u detyrohet të tjerëve. Marrësi ose Owner konfirmon pagesën. Raportimi në pritje nuk ul detyrimin. Detyrimi i klinikës shfaqet më vete. Vetëm një konfirmim mund të prekë bilancin.

**Detyrimet** → shuma e pritshme nga pacientët, klinika më detyrohet, doktorët më detyrohen, u detyrohem doktorëve. Neto për çdo valutë dhe palë, pa përzier pritshmëritë me fitimin e arkëtuar. Filtra sipas afatit, periudhës, palës, statusit dhe valutës. Pagesat ekzistuese të vlefshme ruhen. Kompensimi pa lëvizje parash kërkon vendim të veçantë.

**Mbyllja e arkës** → hapja + hyrjet cash − daljet cash = gjendja e pritshme. Numërimi fizik, diferenca, arsyeja dhe personi përgjegjës ruhen për çdo valutë. Kartat dhe transfertat raportohen veç. Korrigjimet bëhen me veprim të kundërt të gjurmueshëm.

## L1 | Një buton “+ Kosto”

Nga vizita plotëso automatikisht pacientin, vizitën, datën dhe monedhën. Në Financat lejo kosto të përgjithshme pa pacient. Në rrjedhën e shpejtë zgjidh kategorinë, shkruaj shumën dhe ruaj. Trego qartë kush pagoi dhe a është paguar. Furnitori, foto/PDF, shënimi dhe afati janë në “Më shumë”. Kategoritë e shpejta janë laborator, grafi, ushqim, ilaçe, materiale, taksi, hotel dhe tjetër.

- Përdor Expense për pacientin ose vizitën dhe ClinicCost për shpenzimin e përgjithshëm. E njëjta kosto ka vetëm një regjistrim financiar. Përditëso importin e apps/finance/lab_bill.py. Një punë laboratori lidhet me laboratorin, pacientin, doktorin, trajtimin dhe afatin. Gjendja e punës (porositur, mbërritur, dorëzuar) është e pavarur nga gjendja e pagesës. Trego sa i detyrohemi secilit laborator sipas monedhës.
- Shembull: klinika paguan 800 Lek ushqim. Kostoja është 800 Lek. Pacienti nuk detyrohet automatikisht. Nëse zgjidhet “Shto te fatura e pacientit”, propozo shumën të redaktueshme, p.sh. 1 000 Lek, krijo një rresht të lidhur pa fitim për doktorin dhe trego diferencën 200 Lek pasi të arkëtohet. Pagesa direkte nga pacienti te furnitori nuk prek arkën e klinikës.
- Kur vjen fatura mujore PDF, paraqit rreshtat, krahaso furnitorin, numrin e faturës, referencën e punës, datën dhe shumën. Lidh kostot e regjistruara. Shto vetëm të rejat pas konfirmimit. Mos numëro edhe totalin edhe rreshtat. Nëse dokumenti nuk lexohet ose ka diferencë, kërko shqyrtim. Ruaj origjinalin privat.
- Kostoja e laboratorit i zbritet bazës së doktorit vetëm sipas marrëveshjes aktive, një herë. Për raportin e vizitës dallo çmimin, arkëtimin, kostot direkte dhe pagesën e doktorit. Mos e quaj fitim neto pa kostot e tjera.

## L2 | Skaneri → kartela → doktori

Zgjero apps/clinic/lab.py dhe punën periodike të Celery. Në Cilësimet e klinikës aktivizo laboratorin, adresat e verifikuara dhe formatin e dërgesës. Propozo kod unik kërkese pa emër në subjekt, p.sh. KT-4821-X, lidhur me porosinë dhe doktorin. Për pacient të ri pa porosi, kërko të dhënat minimale të strukturuara brenda dërgesës së autorizuar. Mos nxirr diagnoza nga PDF.

1. Merr PDF/grafinë, verifiko burimin dhe llojin, dallo faturën nga grafia. Ruaj origjinalin në hapësirën private të klinikës. Përdor identifikuesin e mesazhit dhe gjurmën e dokumentit për të parandaluar dublikatat, edhe kur emaili ridërgohet. Një gabim gjatë importit duhet të mund të riprovohet.
2. Me porosi të saktë ose identifikues të sigurt që përputhen, lidhe me pacientin. Për pacient të ri të identifikuar qartë krijo kartelë paraprake “Nga skaneri · verifiko”. Kur ka emra të njëjtë, numër familjar, të dhëna kundërthënëse apo vetëm emër, ruaje privatisht te “Për verifikim” pa e shfaqur në kartelën e gabuar.
3. Doktori caktohet nga kërkesa ose takimi i vetëm i konfirmuar. Pa lidhje të qartë, recepsioni zgjedh doktorin. Në listën “Grafi të ardhura” shfaq “Hap kartelën” dhe “Fillo vizitën”. Nëse ekziston vizita e planifikuar, përdore atë. Importi vetë nuk e përfundon vizitën, nuk faturon dhe nuk krijon borxh.
4. Ruaj burimin, kush e verifikoi, ndryshimet e lidhjes dhe mundësinë e korrigjimit. Provo me dy klinika dhe dokumente artificiale. Asnjë skedar real në shërbime të jashtme për testim.

## N1 | Kujtesat

Zgjero apps/clinic/whatsapp.py dhe tasks.py. Një ekran në Cilësime për WhatsApp përmes Meta dhe SMS me ofrues të konfigurueshëm. Ndërprerës të veçantë për takim, kontroll periodik dhe pagesë. Çaktivizuar derisa të konfigurohen dhe testohen. Zgjidh kanalin e preferuar, gjuhën, kontaktin e verifikuar, pëlqimin dhe tërheqjen e tij për çdo pacient.

- Parazgjedhje e propozuar 24 orë para takimit, kujtesë e dytë opsionale 2 orë përpara. Respekto zonën orare dhe orët e qetësisë. Shembull: “Keni takim te [klinika] më [data], në [ora]. Për ndryshime, na kontaktoni në [telefon].” Pa trajtime, diagnoza ose grafi.
- Ndryshimi i orarit zëvendëson kujtesën e vjetër. Anulimi, mbyllja e borxhit, çaktivizimi i modulit ose tërheqja e pëlqimit ndalojnë dërgimin. Kontrollo përsëri para nisjes. SMS rezervë vetëm pas dështimit të konfirmuar të WhatsApp dhe me leje për të dy kanalet.
- Një regjistër për takim, version orari dhe afat njoftimi. Dy punë njëkohësisht nuk dërgojnë dy herë. Dallo “në pritje”, “pranuar nga ofruesi”, “dorëzuar”, “dështuar” dhe “e panjohur”. Trego kostot, kufijtë dhe riprovimin. Përdor modele të miratuara për Meta. Testo me simulim, pastaj me numrin e autorizuar të provës. Pa SMS ose WhatsApp real për pacientët gjatë zhvillimit.

## Q1–R1 | Dorëzimi

- Verifiko Owner, Admin, recepsion, doktor, financë dhe operator me një matricë rolesh, përfshirë rastet kur veprimi duhet të refuzohet. Testo privatësinë e dokumenteve, skadimin e sesioneve, eksportet, kopjen rezervë dhe rikuperimin në një ambient tjetër.
- Regjistro rrugën, klikimet dhe gabimet për çdo rol. Nga kartela hap vizitë, pagesë, takim, preventiv dhe dokument pa kërkuar përsëri pacientin. Mat kohën për gjetje, regjistrim, vizitë, pagesë dhe takim. Synimet fillestare janë 3, 10, 20, 5 dhe 15 sekonda, për t’u matur me përdorues realë.
- Para pilotit provo edhe kalendarin, ndryshimin e terminit, anulimin, kujtesat, laboratorin ekzistues, importin Excel, PDF, sinkronizimin Meta dhe Google në kopje prove. Shëno çfarë mbetet pa verifikuar. Zgjerimet përtej L1, L2 dhe N1 renditen sipas rezultateve të pilotit. Inventari, rezervimet online, portali i pacientit dhe AI janë fazë e mëvonshme.
- **Paketa e pronarit** përmban versionin, llogaritë e provës të ndara sipas rolit, skenarët e pranimit dhe rezultatet, kufizimet, planin e rikthimit, mënyrën e raportimit të problemeve dhe demonstrimin me të dhëna fiktive. Asnjë sekret në dokument.
- **Pronari** provon një ditë pune në DREAM dhe kontrollon arkën. Pastaj pilotohet te një klinikë e vogël, një me disa doktorë dhe një me pacientë ndërkombëtarë. Regjistro kohën, gabimet, nevojën për Excel dhe kërkesat për ndihmë. Pas çdo raundi ekipi teknik korrigjon dhe riprovon. Marketingu përdor vetëm funksionet e provuara, çmimet e miratuara dhe demo fiktive. Çështjet fiskale dhe dokumentet ligjore ndiqen veç me profesionistët e pronarit.
