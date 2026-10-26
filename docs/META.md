# Connecting Meta (Facebook and Instagram): leads and ad spend

**What it gives you:**
- **Leads arrive by themselves.** Every 2 minutes, new leads from your lead forms (Facebook and Instagram) appear in the CRM:
  - name, phone and email
  - the campaign, ad set and ad they came from
  - their form answers, as a note
  - Why not instantly? Meta's instant notifications (webhooks) need the page permission `pages_manage_metadata`, which can change page settings. The CRM stays **read-only**, so it checks every 2 minutes instead (about 6 small read requests a minute, far below Meta's limits).
- **Duplicates are recognised.** A phone number or email already in the CRM joins that person instead of creating a duplicate.
- **Ad spend is fetched every morning**, per campaign and day. Each lead then gets its **cost** automatically: campaign spend that month ÷ leads from that campaign that month.
- **Campaigns page:** spend, leads, patients, cost per lead, cost per patient, and money received per campaign.

**Who does what:**
- **You:** steps 1–5 happen in your Meta accounts. Only you can log in there, and the key goes straight from Meta into the CRM, never into chat or email.
- **Claude:** guides you screen by screen if anything looks different.

> Meta renames its menus from time to time. If a name below doesn't match, look for the closest one, or tell me what you see.

## What you need first
- The clinic's **Meta Business portfolio** (business.facebook.com), with the clinic's Facebook page and ad account in it, and you as an admin.
- The page's lead forms (Instant Forms) that the ads use.

## 1. Create the clinic's own Meta app (once)
1. Go to **developers.facebook.com** → log in → **My Apps → Create app**.
2. Choose the option for **another/other use case**, then the app type **Business**, and link it to the clinic's business portfolio. Then add the product **Marketing API** (Set up); ignore its "create a campaign" tutorial.
3. **Name:** "Dream Dental CRM". **Business portfolio:** the clinic's.
4. Leave it in **development mode**: the app only reads your own business's data.

## 2. A "system user" for the CRM
1. **business.facebook.com → Settings (Business settings) → Users → System users → Add**.
2. **Name:** "CRM". **Role:** Employee if offered (Admin also works: the key's permissions and the asset access below are what limit it).
3. **Assign assets** to it (read-only, checked 2026-10-25):
   - **Pages:** the clinic's page, partial access with **only "Leads"** on.
   - **Ad accounts:** the clinic's ad account, **only "View performance"**. Meta then blocks creating, editing or paying for ads.
   - **Apps:** "Dream Dental CRM", **"Develop app"** (Manage app off).

## 3. Create the access key (token)
1. Still on the system user, press **Generate new token**.
2. **App:** Dream Dental CRM. **Expiry:** **Never**.
3. Tick **only** these five permissions:
   - `leads_retrieval`
   - `pages_show_list`
   - `pages_read_engagement`
   - `pages_manage_ads` (Meta requires it to read lead forms; the page access above limits it to leads)
   - `ads_read`

   Never tick `ads_management` or `business_management`.
4. **Copy the token straight into your password manager.** Meta shows it only once.

## 4. Allow the CRM to see leads
**Settings → Integrations → Leads access** (sometimes under the page settings):
- If lead access is limited to certain people or apps, add the **CRM** system user and the **Dream Dental CRM** app.

## 5. Connect in the CRM
1. CRM → **Settings → Meta**.
2. **Paste the token** and the **ad account ID**: Ads Manager → the account menu, a number. You can type it with or without `act_`.
3. Press **Check and connect**. The CRM asks Meta which pages the key can see.
   - **One page:** chosen automatically.
   - **Several pages:** pick the clinic's.
4. **Lead forms:** all forms are switched on. Untick any you don't want imported, then **Save**.
5. Press **Sync now**. New leads appear under **Leads** and on **Today**, and spend appears under **Campaigns**.

## Good to know
- **Only the last 14 days** are imported (Settings → Meta, changeable 1–90). Older leads in Meta are left out.
- **Any question wording works:** name, phone and email are recognised in any language ("Nom complet", "Numéro whatsapp", "Whatsapp number"…); other answers become a note.
- **Leads without a campaign** came from ads in an ad account the key can't see. They're grouped by their form, both in the Leads filter and on Campaigns. To get their campaigns and spend, assign that ad account to the system user too (View performance only).
- **If Meta refuses later** (key removed, permission changed, password reset on the business): the CRM shows the problem on **Today** (administrators) and on **Settings → Meta**. Nothing is lost; generate a new key and paste it again.
- **The key is stored encrypted** in the database and never shown again. If the CRM's `DJANGO_SECRET_KEY` is ever changed, paste the key once more.
- **Other channels** (Google, flyers, an agency): **Campaigns → + Spend entered by hand**. Use the same campaign name the leads have, and the cost per lead works the same way.
- **Meta's API version:** set in `META_GRAPH_VERSION` (default `v24.0`). Meta retires versions after about two years; when it does, the CRM shows an error and the version is updated (one line).
- **Privacy:** leads come with the person's consent from the Meta form. The form should link to the clinic's privacy notice (PRIVACY.md).
