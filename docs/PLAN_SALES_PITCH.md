# Plan — recorded sales pitch for other doctors (2026-12-01; video made, waiting for the owner to watch it)

## The event
- DREAM hosts an open conference: **1 senior doctor and 20 doctors** who learn from them. All 21 are possible buyers (a clinic of their own now or later).
- There is no time limit, but the whole presentation is **recorded**: Claude makes every part, the demo recording and the voice included
  (owner, 2026-12-01: "I need you to do everything").
  On the day the owner only presses Play and answers questions afterwards.
- Goal: names of clinics that want to be a **founding clinic** (pilot). No contracts on the day (see "Not ready yet").

## Running order (all recorded, about 9 min with the AI voice; each chapter is its own file, so you can pause for questions)
| # | Chapter | Length | On screen |
|---|---|---|---|
| 1 | Opener | 1:30 | Drawn paper cards → the CRM on a laptop and a phone, one short line per shot |
| 2 | The paper drawer | 2:00 | Drawn paper cards flying into the patient list → ~1,000 card photos into digital files in 2 days |
| 3 | Where a clinic loses patients | 4:00 | The road from ad to paying patient (lead → call → preventivo → yes → visit → payment) and where people drop off, with the sample clinic's numbers |
| 4 | Demo: one patient, start to end | 11:00 | Recording of the CRM with made-up data, following "Marco Rossi from Milan": (a) lead arrives from a Facebook ad (b) Today says who to call; call and follow-up logged (c) preventivo in Italian, PDF in ~2 s (d) visit and appointment, also in Google Calendar (e) flights and hotel as expenses, payments in EUR and ALL (f) photos, X-rays, before/after in his folder (g) Finances and Campaigns: what this patient cost and brought in (h) the same on a phone |
| 5 | Is my patients' data safe? | 2:30 | Own private server per clinic, encrypted daily backups with a tested restore, every change in the history, roles, login protection, full exports: "your data stays yours" |
| 6 | DREAM today | 0:45 | True facts only: live since 20 Nov 2026, ~1,000 card photos read in 2 days, PDFs in ~2 s. A filmed DREAM doctor can replace it later |
| 7 | The offer | 2:00 | Founding clinics: what they get, the price, how to start, QR code |
| 8 | End card | stays on | QR and contact, on screen during the questions |

Then live: questions, answered by the owner with Claude's answer sheet (step 7).
No separate slide deck: the video is the presentation.

## Not ready yet (say "pilot"; never show these as done)
- From PLAN_2026-10-28 §H: a product name (another "DentalCRM" exists), a setup wizard that removes DREAM-only things (IT €4 group, warranty file, Italian/Albanian defaults), Meta App Review (to read another clinic's ad leads), Google app verification, terms + privacy policy + data processing agreement, a company to invoice from.
- The screens speak **English and Italian, not Albanian**. WhatsApp (E4) is not built.

## Decisions (made up by Claude on 2026-12-01 at the owner's request; the owner can change any of them)
1. **Event date:** Friday 15 January 2027 (a working date).
2. **Product name: Kartela.** Albanian for the patient card, and close to the Italian "cartella clinica". Other ideas: Dentaro, Poltrona, ChairFlow, Buzëqeshja.
   Not yet checked for trademarks or domains: check before anything is printed.
3. **Offer:** the first 3 founding clinics get setup free (normally €300) and €49 a month locked for 12 months (normally €99), with their own private server included.
   Confirm before the event.
4. **Language: English** for the voice and on-screen text (owner, 2026-12-01: "all of it is in English"). CRM screens English; Marco's PDF Italian.
5. **Voice:** an AI voice in English made on this PC (Kokoro, free, nothing sent outside), since Claude makes everything (owner's OK 2026-12-01).
6. **Numbers: none invented for DREAM.** Only true facts: ~1,000 card photos read in 2 days, PDF in ~2 s, live since 20 November 2026.
   Chapter 3 uses the demo clinic's numbers, shown as "a sample clinic": 3 months, €2,093 ads, 45 leads (≈ €46 each), 37 reached,
   20 preventivi, 7 accepted, 11 expired unanswered. Real DREAM numbers can replace them if the owner gives them.
7. **Before/after and paper cards:** no real photos. The demo uses drawn teeth marked SAMPLE; the paper cards are drawn too.
8. **No doctor testimonial:** nobody films, and invented words must not be put in a real doctor's mouth. Chapter 6 shows true facts instead.
9. **QR:** a WhatsApp chat with the owner (the CRM's developer-credit number, +355 68 303 3333).

## Build steps (each waits for the owner's OK)
1. ✅ **Demo data** (code, this repo, 2026-12-01; 4 tests, 464 passing; loads in ~30 s with 20 real PDFs). Today's sample data is 3 leads and 3 patients: too thin to look real. New command `load_pitch_demo`: ~40 made-up leads and patients over 3 months, Marco's whole story, 2 Meta campaigns with ad spend, preventivi, visits, payments in EUR/ALL, travel rows, sample photos.
   Everything `is_sample=True` (`purge_sample_data` removes it); refuses to run with production settings or when sample data is already there.
   Lists show the SAMPLE badge: the script says so out loud. Before recording, by hand in Settings → Clinic details of the local copy: clinic name
   "Klinika Juaj" ("Your clinic", so every doctor pictures their own) and the Kartela logo. The preventivi use the price list of the copy:
   change it there if DREAM's prices shouldn't be shown to other doctors.
2. ✅ **Script**, word by word with timings: [pitch/SCRIPT.md](pitch/SCRIPT.md) (approved 2026-12-01 in Albanian, then made English).
3. ✅ **Storyboard** (2026-12-01): approved; `storyboard_v2.png` shows the timed version (25 scenes).
4. ✅ **Screen recordings** on the demo copy (Marco's contact and quote clicked live through the screens; the yes, visits, flight and deposit
   done with `demo_media/marco.py`): Playwright does every click of Marco's story at 1920×1080 and takes a sharp screenshot after each one;
   Remotion animates the cursor, zooms and transitions (sharper than a screen video, and easy to match to the voice). The phone part at phone size.
5. ✅ **Voice:** Kokoro `af_heart` at 0.9 speed (8.2 min), one file per scene (`tts/speak.py`); subtitles straight from the script.
6. ✅ **Edit** in Remotion (`node render-video.mjs v1` → `renders/`): chapters, text on top of real screens, zoom on each click, English subtitles. No music unless the owner gives a track. Still frames first → OK → render.
   Files: `<PRODUCT>_pitch_<len>s_16x9_1920x1080_vN.mp4`, one per chapter plus the full one; final render in best quality (not `veryfast`) for the projector.
7. ✅ **Handout and answer sheet** (`handout/Kartela_handout_A4_v1.pdf`, [pitch/ANSWERS.md](pitch/ANSWERS.md)): one A4 page with the QR (printed for 21), and the owner's answers to the hard questions (price, "what if you stop?", data, importing old files, contract, Albanian, support).
8. **Test run at the venue:** projector, sound, play from the laptop offline, a copy on a USB stick.

Not planned (ask if wanted): a demo server so the doctors try it on their phones (≈ 1 h + €6/month, NEW_CLINIC.md); a 9:16 Instagram cut of the opener; an Albanian UI (decide after the event, from the interest).

## Where things live
- This plan and the script: `docs/` (pushed).
- Video project, recordings and renders: `Downloads/Dental CRM/Pitch/` on the PC (not in the repo): `video/` (Remotion; `node render-stills.mjs <name>`
  makes the key frames and the sheet), `shots/` (screenshots), `demo_media/` (the demo copy's files).
- Demo copy of the CRM: http://127.0.0.1:8001, Docker container `pitchdemo-web` with its own database `pitchdemo` (your own CRM on :8000 is
  untouched). Remove when done: `docker rm -f pitchdemo-web`, then `docker exec dreamdentalcrm-db-1 dropdb -U dentalcrm pitchdemo`.
  Screenshots hide the dev-only "Local test copy" strip and use the front-desk login, so the Owner-only backup notice doesn't show.

## Privacy
Real patients never appear: recordings come only from the demo copy with demo data, the paper cards are drawn, and every frame is checked before the render.
