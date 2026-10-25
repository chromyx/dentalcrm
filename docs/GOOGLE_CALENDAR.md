# Connecting Google Calendar

**What it does:** the CRM shows these in the clinic's Google Calendar, so they're on every phone:
- visits (all-day, from arrival to departure)
- appointments
- calls and video calls
- flight landings, flights home and pickups

**How it works:**
- It's one way: you plan in the CRM, and Google shows it. Every 5 minutes the CRM adds, changes or removes events so the calendar matches. A change made in Google is overwritten by the CRM.
- **Privacy:** by default, events show only the patient's **initials** (e.g. "G.B. · Implants"). They never show phone numbers, notes or prices. Full names can be switched on in Settings → Google Calendar.

**Who does what:**
- **You:** steps 1–4 in Google. The logins are yours.
- **Claude:** guides you if a screen looks different.

## 1. A Google Cloud project (once)
1. Go to **console.cloud.google.com**, logged in with the clinic's Google account.
2. Top bar → project picker → **New project** → name "Dream Dental CRM" → **Create**.
3. **APIs & Services → Library** → search **Google Calendar API** → **Enable**.

## 2. The consent screen
1. **APIs & Services → OAuth consent screen** (or "Google Auth Platform"). Click **Get started**.
2. **App name:** "Dream Dental CRM". **Support email:** yours.
3. **Audience:**
   - **Internal** if the clinic uses Google Workspace.
   - Otherwise **External**. Then under **Test users**, add the clinic's Google address. In "Testing" mode only the test users can connect, which is all we need.
4. Save.

## 3. The OAuth key
1. **APIs & Services → Credentials → Create credentials → OAuth client ID**.
2. **Application type:** **Web application**. **Name:** "CRM".
3. **Authorised redirect URIs → Add URI:** copy the exact address shown on the CRM page **Settings → Google Calendar**.
   - On this PC it's `http://localhost:8000/settings/google/callback/`.
   - After going live, add the live one too: `https://crm.yourdomain.com/settings/google/callback/`.
4. **Create.** Copy the **Client ID** and **Client secret** into your password manager.

## 4. Connect in the CRM
1. **Settings → Google Calendar**.
2. Paste the **Client ID** and **Client secret**, then **Save**.
3. Click **Connect with Google** and log in with the clinic's Google account.
   - If Google warns "Google hasn't verified this app", that's your own app in testing mode. Choose **Continue**.
4. Allow access to Google Calendar.
5. You return to the CRM. A calendar called **"Dream Dental CRM"** now exists in your Google Calendar, with everything in it.
6. On your phone's Google Calendar app, make sure that calendar is ticked as visible.

## Good to know
- **If Google refuses later** (access removed, password change on some accounts, testing-mode keys after 7 days in some cases): the CRM shows it on **Today** (administrators) and in **Settings → Google Calendar**. Press **Connect again**.
- **About "Testing" mode:** Google may expire the key every 7 days for **External** apps that are still in testing. If that happens, publish the app on the consent screen ("In production"). For a clinic's own single account, Google does not require a review for this.
- **Disconnecting** keeps the events already in Google; delete the "Dream Dental CRM" calendar there if you want them gone.
