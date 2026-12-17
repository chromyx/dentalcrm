# Kartela · Lëshimi i pilotit: përditësimi, kthimi, kufijtë

Hapat u provuan më 16 dhjetor 2026 me të dhëna fiktive (`../rehearsal-pilot/run.sh`), nga versioni i gjallë `d133355` te `2873f94`.
Asgjë nuk u publikua. Publikimi kërkon miratimin e pronarit.

## Para lëshimit
1. **Bashkimi me `main`.** Më 16 dhjetor u integrua lokalisht `8e0714f` nga main mbi pilotin `b55efa0`. U zgjidhën 8 përplasje. Para publikimit kontrollo përsëri versionin e main dhe atë të instaluar. Rishiko çdo ndryshim të ri veçmas. Përsërit provën e përditësimit dhe kthimit nga versioni real, me të dhëna fiktive. Publikimi pret miratimin e pronarit.
2. **Shenjo versionin.** Shkruaj commit-in e gjallë dhe atë të ri. Pa to nuk ka kthim të sigurt.
3. **Kopje rezervë menjëherë para përditësimit:** Cilësimet → Kopjet rezervë → Bëj kopje tani = OK. Shëno dosjen (p.sh. `manual/…`).
4. **Ruaj listën e migrimeve të vjetra**, te Terminali i `web`: `python manage.py showmigrations --plan | grep '\[X\]' | awk '{print $2}' > /tmp/old-plan.txt` dhe kopjoje jashtë serverit.

## Përditësimi
Coolify → Redeploy. `web` zbaton migrimet vetë, pastaj niset `worker`. Kontrollo: Cilësimet → Kontrolli i sistemit, një kartelë, kalendarin, Financat.

## Kthimi mbrapsht
**A. Brenda pak orësh, kur asgjë e re nuk duhet ruajtur.** Me versionin **e ri** ende në punë, kthe çdo aplikacion te numri i vjetër, pastaj vendos versionin e vjetër:
`accounts 0001`, `clinic 0010`, `core 0020`, `finance 0009`, `people 0016`, `visits 0007` (`python manage.py migrate <aplikacioni> <numri>`; skripti `../rehearsal-pilot/rollback.py`).
Në provë 298 rreshtat e klinikës dolën me të njëjtat vlera si para përditësimit. Mos e vendos kodin e vjetër pa këtë hap: baza e re ka fusha që ai nuk i plotëson.
**Humbet** çdo gjë e tabelave të reja: oraret, mungesat, kërkesat, lista e pritjes, përgjigjet WhatsApp, faturat dhe porositë e laboratorit, balancat e reja.
Pagesat dhe vizitat e bëra **pas** përditësimit nuk u provuan në këtë rrugë: krahasoji me arkën.
**B. Kur ka dyshim për të dhënat.** Kthe kopjen rezervë të hapit 3 në një bazë bosh me versionin e vjetër (BACKUPS.md → Disaster recovery). Humbet gjithë puna pas saj.

## Kopja rezervë në server tjetër
U provua: server tjetër baze, vëllime bosh, vetëm skedarët e kopjes. 14 sekonda, çdo rresht dhe skedar i njëjtë, pronari hyn dhe hap grafinë.
Duhen nga menaxheri i fjalëkalimeve: `BACKUP_ENCRYPTION_KEY` dhe `DJANGO_SECRET_KEY`. Me një `DJANGO_SECRET_KEY` tjetër paneli e sheh si instalim tjetër dhe çelësat e lidhjeve (Meta, e-maili) shkruhen sërish.

## Kufijtë e njohur
- Pa provë reale: WhatsApp, SMS, serveri i e-mailit, kutia e laboratorit, skanerët, R2 dhe B2. Dërgimet mbeten të fikura.
- "Server tjetër" ishte kontejner tjetër në të njëjtin kompjuter, jo Hetzner tjetër.
- Të dhënat e provës janë të vogla (24 pacientë). Koha e përditësimit me bazën e DREAM nuk u mat.
- Klinika e re nis me listën e çmimeve dhe tekstet e preventivit të DREAM (vendim i pronarit më poshtë te DOREZIMI).
