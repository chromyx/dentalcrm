# Kartela — script of the recorded pitch (draft 3, 2026-12-01: approved in Albanian, now all in English, voice by AI)

Plan: [PLAN_SALES_PITCH.md](../PLAN_SALES_PITCH.md). **Voice** and on-screen text are English, spoken by an AI voice (about 140 words a minute);
**screen** notes are for the edit. `[pause]` = 1–2 seconds of silence. `[CONFIRM]` = the owner checks it before recording.
Chapter 3's numbers come from the demo clinic (`load_pitch_demo`) and are always called "a sample clinic", never DREAM's.
Every claim below was checked against the CRM on 2026-12-01; don't add features the CRM doesn't have.

---

## 1 · Opening (1:30)
**Screen:** drawn paper cards fall into place (never real cards) → text *"This was our archive."* → laptop with the Today page → *"Today: one screen."*
→ the same on a phone → *"In your pocket too."* → Kartela logo: *"Dental clinic software, built inside a dental clinic."*

**Voice** (starts on the laptop shot):
> Good morning, doctors. In the next ten minutes I'll show you how a dental clinic with patients from Italy runs: from an ad on Facebook to the very last visit. All of it in one program. It's called Kartela.

## 2 · The paper drawer (2:00)
**Screen:** the drawn cards fly into the patient list → the patient list with a name typed in the search (demo data).

**Voice:**
> Let's start with a drawer. At DREAM, every patient's story lived on a paper card: the name, the phone number, what was done, what was paid. When a patient called from Milan, someone had to get up, find the card and read it, if it could be read. [pause]
>
> Last year we photographed the cards. Artificial intelligence read them, and the clinic approved them. In two days, about a thousand card photos became digital files: with the name, the phone number, the photo of the card, and every payment that had a date. [pause]
>
> Today, when an old patient calls, we find them by typing their name. But the cards were only the start. The real problem wasn't paper. It was time, and the patients we lost along the way.

## 3 · Where clinics lose patients (4:00)
**Screen:** an animated funnel, one bar at a time, title *"A sample clinic · 3 months"*:
**€2,093** on ads → **45** leads (≈ **€46** each) → **37** reached → **20** quotes → **7** yes.
Then big and red: *"11 quotes expired without an answer."* Then: *"How do I stop losing the patients I already have?"*

**Voice:**
> You know the clinical side far better than I do. What dental school rarely teaches is the road a patient travels before they sit in your chair. [pause]
>
> The road has a few steps. An ad on Facebook or Instagram. Someone fills in a form: that's a lead. The clinic calls them. Sends a quote. The patient says yes. They come for the first visit, then the second, and they pay. At every step, someone drops out.
>
> Let's look at a sample clinic, with invented numbers that are very close to real life. In three months, the clinic spent about two thousand euros on ads and got forty-five leads: about forty-six euros for every person who left their name. [pause]
>
> The clinic managed to speak with thirty-seven of them. The others never answered. Twenty received a quote. Seven said yes.
>
> And here's the part that matters most: eleven quotes simply expired. No yes, no no. Nobody called them again. [pause]
>
> Every forgotten quote is a patient whose ad you've already paid for, and who may have gone to another clinic. So the question isn't only how to find more patients. It's: how do I stop losing the ones I already have?
>
> The answer is simple and hard at the same time: every person needs a next step, with a date. Who calls them, when, and about what. Kartela shows you that every morning, on a single page. Let's see it.

## 4 · Demo: one patient, start to finish (11:00)
Recorded on the local demo copy (`load_pitch_demo`, clinic name "Klinika Juaj"). Marco Rossi is today's new lead;
the Playwright script does every click in a–e live; f–g use the finished patient Giulia Bianchi.

### 4a · The lead arrives (1:00)
**Screen:** Today page; Marco Rossi among the new leads, campaign "Impianti dentali Italia". Zoom on the SAMPLE badge, then on Marco. Click → his file.

**Voice:**
> This is the first screen the front desk opens every morning. One note: every name with a SAMPLE badge is invented. There are no real patients in this video. [pause]
>
> At the top, a new lead: Marco Rossi. He filled in the form twenty-five minutes ago, from the ad "Impianti dentali Italia". Nobody copied him over from Facebook: at DREAM, leads arrive by themselves, every two minutes. Below him, everyone who needs a call today, and everyone who's overdue.

### 4b · First contact (1:15)
**Screen:** hover the WhatsApp button (don't open it) → Log contact: WhatsApp · Interested · "Wants 4 implants, sending his panoramic X-ray" · next follow-up tomorrow "Send quote" → Save → back on Today.

**Voice:**
> One click opens WhatsApp with Marco's number. After the chat, the front desk writes down what happened: how they talked, how it went, a few words. And the most important part: the next step. Tomorrow, send the quote. [pause]
>
> If nobody does it tomorrow, Marco shows up on Today as overdue until someone calls him. Nobody gets lost in a notebook any more.

### 4c · A quote in two seconds (2:00)
**Screen:** Make patient → Quotes → new quote. Pick "Impianto dentale premium in titanio + moncone", teeth `36 46 15 25` (quantity becomes 4), "Corona definitiva in zirconia" on the same teeth, the 3D study shows *Gratis*. Language Italiano. Save → Send → the PDF opens: page 1 (table by arch, standard vs offer price, total), then terms, price list, warranty. Scroll.

**Voice:**
> Marco sends his panoramic X-ray. The doctor decides: four implants and four zirconia crowns. The front desk picks them from the price list and types the teeth. The quantity fills itself in. The implant study with the 3D scan shows as free, the way the clinic set it up.
>
> Marco speaks Italian, so the quote comes out in Italian. One click, and in about two seconds we have the PDF: the logo, a table by arch, the standard price and the offer price, the saving, fifty-fifty payment, the terms, the warranty and the full price list. Ready to send on WhatsApp. [pause]
>
> Once it's sent, this quote never changes. If the plan changes, we make version two, and the first one stays exactly as the patient saw it.

### 4d · The yes, the visits, the calendar (1:45)
**Screen:** Accepted → Plan visits (Visit 1 and Visit 2, each half) → add an appointment to Visit 1 (in 3 weeks, 10:00, Implants) → Calendar week with the other sample patients.

**Voice:**
> Two days later Marco says yes. We note it, with no signatures and no paper. Kartela creates both visits by itself: the first is worth half of the quote, the second the other half.
>
> We give the first visit a time, and there it is on the clinic's calendar, next to the other patients of the week. If the doctor wants, the calendar also flows into Google Calendar, on their phone.

### 4e · Travel and payments (1:45)
**Screen:** Visit 1 → add flight Ryanair BGY → TIA, lands 9:00 (the visit date fills itself) → hotel 3 nights → payment: Deposit €300, bank transfer → Money tab (price, paid, balance).

**Voice:**
> Marco books his flight: Bergamo to Tirana, landing at nine. We type it once: the visit picks up its date by itself, and the front desk sees the arrival on the calendar for the airport pickup. The hotel: three nights.
>
> Marco sends a three-hundred-euro deposit by bank transfer. The Money tab shows everything: what the treatment costs, what he's paid, what's left. If a patient pays in lek, Kartela keeps the amount in lek and its value in euros at that day's rate. So reports don't change when the rate changes, and euros and lek are never mixed in one total.

### 4f · Three months later: the full file (1:30)
**Screen:** Giulia Bianchi (completed): the pinned note on top → Documents: before and after side by side, the X-ray → Visits (both done) → Money (paid in full: card in EUR, cash in ALL).

**Voice:**
> Now let's jump three months ahead, to a patient who has finished her treatment: Giulia. The file always has the same six tabs: overview, quotes, visits, money, documents, details. And at the top, always: the important notes. "Allergic to penicillin" no longer gets lost at the bottom of a card. [pause]
>
> In documents, the before and after photos, side by side. Here they're drawings, because we never show real patients' photos. X-rays are kept exactly as they arrive, without losing any detail, and iPhone photos open without a problem.

### 4g · Campaigns and finances (1:30)
**Screen:** Campaigns page (spend per campaign, leads, cost per lead) → Giulia's file: "came from Impianti dentali Italia, cost €…" → Finances page (received, costs, margin, who still owes, 12-month chart).

**Voice:**
> Now the question every clinic owner asks: are my ads paying for themselves? The campaigns page takes the spend from Meta every day and shares it out over every lead. For Giulia we know exactly which ad she came from and what she cost.
>
> The finances page brings it all together: what came in, what went out, ads, flights, hotels, what's left, and who still owes money. No spreadsheets and no sums at the end of the month.

### 4h · On the phone (0:45)
**Screen:** phone size: Today with the bottom bar → leads grouped → Marco's file.

**Voice:**
> All of this works on a phone too, and it installs like an app, without an app store. The doctor checks tomorrow's patients from home; the front desk logs calls from the corridor.

## 5 · Is my patients' data safe? (2:30)
**Screen:** simple icons, one per point, over a blurred Today page.

**Voice:**
> Now the most important question for a doctor: where does my patients' data go? [pause]
>
> First: every clinic has its own server. Your data never sits next to another clinic's. And it stays yours: you can download all of it, whenever you want.
>
> Second: every day an encrypted copy goes to a different place. And we regularly check that the copy really restores, because a backup you never test isn't a backup.
>
> Third: every change is kept in a history. Who, what, when. If a price changes or a payment is deleted, you know.
>
> Fourth: every person has their own role. Staff don't see everything the owner sees. And anyone guessing passwords gets locked out.
>
> And patients' photos never have a public link: they open only after you log in.

## 6 · DREAM today (0:45)
**Screen:** four true facts over a blurred Today page. (A filmed DREAM doctor can replace this chapter later; never put invented words in a real doctor's mouth.)

**Voice:**
> DREAM Dental Clinic has run on Kartela since the twentieth of November. About a thousand paper-card photos, read in two days. Every quote a PDF in about two seconds, in Italian or English. This isn't a prototype: it's what the clinic opens every morning.

## 7 · The offer (2:00)
**Screen:** three cards: *Your own private server* · *Set up with your prices* · *Direct support*. Then the price [CONFIRM]. Then the QR code.

**Voice:**
> Kartela was built inside a clinic, for clinics. Now we're opening it up, carefully: to three first clinics, our founding clinics.
>
> What you get: your own private server, the setup, your own price list and logo on your quotes, and direct help, by phone.
>
> The price: setup free instead of three hundred euros, and forty-nine euros a month, locked for twelve months, instead of ninety-nine. [CONFIRM]
>
> To be honest with you: this is a pilot. The screens are in English and Italian. Some connections, like automatic leads from Meta for your clinic, need Meta's approval, and we'll tell you exactly when. That's why the first clinics pay less, and why their feedback shapes the next version. [pause]
>
> If you'd like to be one of the three, scan the code. It opens a WhatsApp chat with us. You don't sign anything today: just tell us your clinic's name.

## 8 · The end (stays on during the questions)
**Screen:** Kartela logo, the QR code, a WhatsApp number, *"Questions?"*

**Voice:**
> Thank you. Now, your questions.
