"""Connecting to Meta, importing leads, syncing ad spend, and the lead-cost and campaign figures."""

import re
import unicodedata
from datetime import date, datetime, timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.audit import recorder
from apps.core import modules
from apps.people import services as people
from apps.people.models import Lead, LeadSource, Note, Person

from . import meta
from .models import AdSpend, CampaignGroup, MetaConnection, MetaForm, SyncRun

ZERO = Decimal("0")
LEAD_FIELDS = "id,created_time,field_data,ad_id,ad_name,adset_id,adset_name,campaign_id,campaign_name,form_id,platform"
# Forms ask in any language and with custom questions ("Nom complet", "Numéro whatsapp"…), so fields are recognised
# by words in their name. Order matters: the first matching question wins.
FULL_NAME_WORDS = ("full_name", "full name", "nome_completo", "nome completo", "nom_complet", "nom complet", "nome e cognome",
                   "name", "nome", "nom")
FIRST_NAME_WORDS = ("first_name", "first name", "prénom", "prenom", "nome")
LAST_NAME_WORDS = ("last_name", "last name", "surname", "cognome", "nom de famille")
PHONE_WORDS = ("phone", "telefon", "téléphone", "whatsapp", "cellulare", "mobile", "numéro", "numero", "number")
EMAIL_WORDS = ("email", "e-mail", "mail")
NOT_A_NAME = ("url", "inbox", "country", "pays", "paese", "city", "città", "ville")


def _find(answers, words, exclude=()):
    for key, value in answers.items():
        if value and any(w in key for w in words) and not any(x in key for x in exclude):
            return key
    return None


# ---------- Connection ----------

def _record(kind, func):
    """Run one sync step, keep a log row, remember the last error on the connection."""
    run = SyncRun.objects.create(kind=kind)
    conn = MetaConnection.get()
    try:
        run.count = func(conn) or 0
        run.ok = True
        if not problems():  # only clear the warning once every part (forms, leads, spend) works again
            conn.last_error = ""
    except meta.MetaError as exc:
        run.error = conn.last_error = str(exc)[:1000]
        conn.last_error_at = timezone.now()
    run.finished_at = timezone.now()
    run.save()
    if kind == SyncRun.Kind.LEADS and run.ok:
        conn.last_leads_sync = run.finished_at
    if kind == SyncRun.Kind.SPEND and run.ok:
        conn.last_spend_sync = run.finished_at
    conn.save()
    return run


def problems():
    """The latest run of each kind that failed: one failing part is never hidden by another part succeeding."""
    found = []
    for kind in SyncRun.Kind.values:
        last = SyncRun.objects.filter(kind=kind).exclude(finished_at=None).first()
        if last and not last.ok:
            found.append(last)
    return found


def connect(token, ad_account_id=""):
    """Check the key with Meta, store it encrypted, and list the pages it can see. Raises MetaError if refused."""
    token = token.strip()
    pages = meta.get_all("me/accounts", token, fields="id,name")
    if not pages:
        raise meta.MetaError(_("This key doesn't give access to any Facebook page. Assign the clinic's page to the system user."))
    conn = MetaConnection.get()
    conn.set_token(token)
    account = ad_account_id.strip()
    if account:  # left empty when only the key is changed: keep the saved ad account
        conn.ad_account_id = account if account.startswith("act_") else f"act_{account}"
    conn.connected_at = timezone.now()
    if len(pages) == 1 or not any(p["id"] == conn.page_id for p in pages):
        conn.page_id, conn.page_name = pages[0]["id"], pages[0].get("name", "")
    conn.last_error = ""
    conn.save()
    return pages


def choose_page(page_id, pages):
    conn = MetaConnection.get()
    page = next((p for p in pages if p["id"] == page_id), None)
    if page:
        conn.page_id, conn.page_name = page["id"], page.get("name", "")
        conn.save()
    return conn


def disconnect():
    conn = MetaConnection.get()
    conn.token_encrypted, conn.page_id, conn.page_name = "", "", ""
    conn.save()


def _page_token(conn, page_id=None):
    return meta.get(page_id or conn.page_id, conn.token, fields="access_token")["access_token"]


def _pages(conn):
    """Every Facebook page the key can see (Dream Dental Deni, Dream Dental IT...): {id: name}."""
    pages = {p["id"]: p.get("name", "") for p in meta.get_all("me/accounts", conn.token, fields="id,name")}
    if conn.page_id and conn.page_id not in pages:
        pages[conn.page_id] = conn.page_name
    return pages


def refresh_forms():
    """Fetch the lead forms of every page. New forms are imported by default; switched-off forms stay off."""
    def run(conn):
        count = 0
        for page_id, page_name in _pages(conn).items():
            for f in meta.get_all(f"{page_id}/leadgen_forms", _page_token(conn, page_id),
                                  fields="id,name,status,leads_count,expired_leads_count"):
                MetaForm.objects.update_or_create(form_id=f["id"], defaults={
                    "name": f.get("name", f["id"])[:200], "status": f.get("status", "")[:20],
                    "page_id": page_id, "page_name": page_name[:200],
                    "meta_leads": f.get("leads_count"), "meta_expired": f.get("expired_leads_count")})
                count += 1
        return count
    return _record(SyncRun.Kind.FORMS, run)


# ---------- Leads ----------

def sync_leads():
    """Import new leads from every switched-on form. Safe to run as often as wanted: each lead is imported once."""
    conn = MetaConnection.get()
    if not (conn.is_connected and conn.active):
        return None

    def run(conn):
        tokens, count = {}, 0
        for form in MetaForm.objects.filter(import_enabled=True).exclude(status__in=["ARCHIVED", "DELETED"]):  # those get no new leads
            if not modules.on("meta"):  # switched off while this run was under way: the rest waits
                break
            page_id = form.page_id or conn.page_id
            if page_id not in tokens:
                tokens[page_id] = _page_token(conn, page_id)
            page_token = tokens[page_id]
            window_start = timezone.now() - timedelta(days=conn.import_days)
            since = max(form.last_lead_at - timedelta(minutes=1), window_start) if form.last_lead_at else window_start
            params = {"fields": LEAD_FIELDS, "limit": 100,
                      "filtering": [{"field": "time_created", "operator": "GREATER_THAN", "value": int(since.timestamp())}]}
            for data in meta.get_all(f"{form.form_id}/leads", page_token, **params):
                if _received(data.get("created_time")) < window_start:
                    continue  # Meta's filter is the main guard; this keeps older leads out whatever Meta sends
                lead, created = import_lead(data)
                count += created
                if created and conn.old_before and lead.received_at < conn.old_before:
                    mark_old(lead)  # from before the CRM, whichever import brings it
                if lead and (form.last_lead_at is None or lead.received_at > form.last_lead_at):
                    form.last_lead_at = lead.received_at
            form.save()
        if count:
            apply_older_forms()
        return count
    return _record(SyncRun.Kind.LEADS, run)


def import_everything():
    """Once (and again whenever wanted): every lead Meta still has, from every page and every form, archived ones
    too, with no date limit. Meta keeps lead details for about 90 days, so older ones can't come back.
    Leads older than the oldest one in the CRM before the first full import are marked Old (kept out of the daily
    lists). Leads already in the CRM get what they were missing, the form answers included.
    Returns the run (count = leads added)."""
    def run(conn):
        old_cutoff(conn)
        refresh_forms()
        added = 0
        tokens = {}
        for form in MetaForm.objects.all():
            if not modules.on("meta"):  # switched off while this run was under way
                return added
            page_id = form.page_id or conn.page_id
            if page_id not in tokens:
                tokens[page_id] = _page_token(conn, page_id)
            for data in meta.get_all(f"{form.form_id}/leads", tokens[page_id], limit_pages=500,
                                     fields=LEAD_FIELDS, limit=100):
                lead, created = import_lead(data)
                if lead is None:
                    continue
                if created:
                    added += 1
                    if lead.received_at < conn.old_before:
                        mark_old(lead)
                if form.last_lead_at is None or lead.received_at > form.last_lead_at:
                    form.last_lead_at = lead.received_at
            form.save()
        conn.last_full_import = timezone.now()
        conn.save(update_fields=["last_full_import"])
        apply_older_forms()
        return added
    return _record(SyncRun.Kind.LEADS, run)


def apply_older_forms():
    """Every lead of a form ticked "Older" is Older (the Owner's only), every lead of an unticked Meta form is not;
    a person is the Owner's only when all their leads are Older and they are not a patient. Returns leads changed."""
    older_forms = list(MetaForm.objects.filter(is_older=True).values_list("form_id", flat=True))
    other_forms = list(MetaForm.objects.filter(is_older=False).values_list("form_id", flat=True))
    to_older = Lead.with_older.filter(form_id__in=older_forms, is_older=False)
    back = Lead.with_older.filter(form_id__in=other_forms, is_older=True, external_id__startswith="meta:")
    people_ids = set(to_older.values_list("person_id", flat=True)) | set(back.values_list("person_id", flat=True))
    changed = to_older.update(is_older=True) + back.update(is_older=False)
    for person in Person.all_objects.filter(pk__in=people_ids):
        only_older = not Lead.with_older.filter(person=person, is_older=False).exists()
        owner_only = only_older and not hasattr(person, "patient")
        if person.owner_only != owner_only:
            Person.all_objects.filter(pk=person.pk).update(owner_only=owner_only)
    return changed


def old_cutoff(conn=None):
    """Leads received before this are Old: when the CRM started, i.e. the oldest lead it had before imports went
    further back (set by migration 0008; on a new install, the oldest lead at the first full import)."""
    conn = conn or MetaConnection.get()
    if conn.old_before is None:
        first = Lead.with_older.filter(external_id__startswith="meta:").order_by("received_at").first()
        conn.old_before = first.received_at if first else timezone.now()
        conn.save(update_fields=["old_before"])
    return conn.old_before


def mark_old(lead):
    from apps.core.models import Tag

    with recorder.system():
        lead.is_old = True
        lead.save(update_fields=["is_old"])
        if not lead.person.leads.filter(is_old=False).exists():  # the tag only when all their leads are Old
            lead.person.tags.add(Tag.objects.get_or_create(name="Old")[0])


# ---------- The Owner's CSV files from Meta (Leads Center / Ads Manager "Download") ----------

META_COLUMNS = {"id", "created_time", "ad_id", "ad_name", "adset_id", "adset_name", "campaign_id", "campaign_name",
                "form_id", "form_name", "is_organic", "platform", "lead_status"}


def import_csv(files):
    """Leads from Meta's CSV downloads, for leads Meta no longer gives out. Each file is one form.
    Already in the CRM (same Meta lead): left as it is, only missing details are filled in. Meta's test leads are
    skipped. A Dream Dental form (it matches a campaign group, e.g. IT or Deni) is a normal lead, Old when it is from
    before the CRM, like the leads Meta still gives. Any other form (e.g. the French webinars) is Older: the Owner's
    only, never in the daily lists, Campaigns or Finances. Returns {"added", "old", "older", "already", "tests", "skipped"}."""
    import csv
    import io

    groups = list(CampaignGroup.objects.all())
    cutoff = old_cutoff()
    out = {"added": 0, "old": 0, "older": 0, "already": 0, "tests": 0, "skipped": 0}
    for upload in files:
        text = upload.read().decode("utf-8-sig", errors="replace")
        rows = list(csv.DictReader(io.StringIO(text)))
        if not rows or "id" not in rows[0] or "created_time" not in rows[0]:
            out["skipped"] += len(rows)  # not a Meta lead file (e.g. Leads Center's own list)
            continue
        for form_id, form_name, campaign in {(r.get("form_id"), r.get("form_name"), r.get("campaign_name"))
                                             for r in rows if r.get("form_id")}:
            MetaForm.objects.get_or_create(form_id=form_id, defaults={
                "name": (form_name or form_id)[:200], "import_enabled": False, "status": "csv",
                "is_older": group_for(campaign, form_name, groups=groups) is None})  # not Dream Dental: Older
        for row in rows:
            if "test lead" in " ".join(v or "" for v in row.values()) or (row.get("email") or row.get("e-mail")) == "test@meta.com":
                out["tests"] += 1
                continue
            answers = [{"name": k, "values": [v]} for k, v in row.items()
                       if k and k not in META_COLUMNS and (v or "").strip()]
            data = {k: row.get(k) or "" for k in META_COLUMNS - {"lead_status", "is_organic"}}
            data["created_time"] = _csv_time(row.get("created_time"))
            data["field_data"] = answers
            if Lead.all_objects.filter(external_id=f"meta:{row['id']}").exists():
                import_lead(data)  # fills only what is missing; the lead keeps its labels
                out["already"] += 1
                continue
            same = _same_lead_in_crm(data)
            if same is not None:  # the same lead under Meta's other ID: only its missing answers are added
                if not same.form_answers and answers:
                    with recorder.system():
                        same.form_answers = _answers_as_asked(answers)
                        same.save(update_fields=["form_answers"])
                out["already"] += 1
                continue
            dental = group_for(row.get("campaign_name"), row.get("adset_name"), row.get("ad_name"), row.get("form_name"),
                               groups=groups) is not None
            lead, created = import_lead(data)
            if not created:
                out["already"] += 1
                continue
            out["added"] += 1
            if not dental:
                with recorder.system():
                    lead.is_older = True
                    lead.save(update_fields=["is_older"])
                    if lead.person.leads.count() == 0 and not hasattr(lead.person, "patient"):  # nobody else knows them
                        lead.person.owner_only = True
                        lead.person.save(update_fields=["owner_only"])
                out["older"] += 1
            elif lead.received_at < cutoff:
                mark_old(lead)
                out["old"] += 1
    apply_older_forms()
    return out


def _same_lead_in_crm(data):
    """Meta's CSV files carry other lead IDs than its API: the same person arriving at the same second is the same lead.
    Returns that lead, or None."""
    answers = _answers(data.get("field_data"))
    phone_key, email_key = _find(answers, PHONE_WORDS, ("url",)), _find(answers, EMAIL_WORDS, ("url",))
    try:
        phone = people.normalize_phone(answers[phone_key]) if phone_key else ""
    except ValidationError:
        phone = ""
    email = answers[email_key] if email_key and "@" in answers[email_key] else ""
    if not (phone or email):
        return None
    who = Q(person__phone=phone) if phone else Q()
    if email:
        who = who | Q(person__email__iexact=email) if phone else Q(person__email__iexact=email)
    return Lead.all_objects.filter(who, received_at=_received(data.get("created_time"))).first()


def _csv_time(text):
    """"2026-10-01T17:40:30-07:00" (CSV) → "2026-10-01T17:40:30-0700" (the API's form)."""
    text = (text or "").strip()
    if len(text) > 6 and text[-3] == ":" and text[-6] in "+-":
        text = text[:-3] + text[-2:]
    return text


def nationality_from_phone(phone):
    """The country of the phone number's prefix (+33 → France), the best guess of a lead's nationality."""
    import phonenumbers
    from phonenumbers import geocoder

    try:
        region = phonenumbers.region_code_for_number(phonenumbers.parse(phone)) if phone else None
    except phonenumbers.NumberParseException:
        return ""
    if not region or region == "ZZ":
        return ""
    try:  # +39 is shared with the Vatican, so the plain country lookup gives nothing for Italy: name the region instead
        return geocoder._region_display_name(region, "en") or region
    except Exception:
        return region


def _answers(field_data):
    return {(f.get("name") or "").strip().lower(): ", ".join(v for v in f.get("values", []) if v).strip()
            for f in field_data or []}


def _answers_as_asked(field_data):
    """{question as Meta names it: answer}, for the Excel of every lead."""
    return {(f.get("name") or "").strip(): ", ".join(v for v in f.get("values", []) if v).strip()
            for f in field_data or [] if f.get("name")}


def _received(text):
    try:
        return datetime.strptime(text, "%Y-%m-%dT%H:%M:%S%z")
    except (TypeError, ValueError):
        return timezone.now()


def import_lead(data):
    """One lead from Meta -> (Lead, created). The same Meta lead is never imported twice. A known phone or email
    joins the existing person (a returning contact) instead of creating a duplicate. The CRM's own work: not written
    to the history of changes."""
    with recorder.system():
        return _import_lead(data)


@transaction.atomic
def _import_lead(data):
    external_id = f"meta:{data['id']}"
    existing = Lead.all_objects.filter(external_id=external_id).select_related("person").first()
    answers = _answers(data.get("field_data"))
    used = set()
    first_key, last_key = _find(answers, FIRST_NAME_WORDS, NOT_A_NAME), _find(answers, LAST_NAME_WORDS, NOT_A_NAME)
    if first_key and last_key and first_key != last_key:
        full, used = f"{answers[first_key]} {answers[last_key]}", {first_key, last_key}
    else:
        name_key = _find(answers, FULL_NAME_WORDS, NOT_A_NAME + EMAIL_WORDS + PHONE_WORDS)
        full, used = (answers[name_key], {name_key}) if name_key else ("", set())
    full = " ".join(unicodedata.normalize("NFKC", full).split())  # "𝑮𝒊𝒐𝒓𝒈𝒊𝒂" (fancy letters) -> "Giorgia", searchable
    phone_key = _find(answers, PHONE_WORDS, ("url",))
    email_key = _find(answers, EMAIL_WORDS, ("url",))
    raw_phone = answers[phone_key] if phone_key else ""
    email = answers[email_key] if email_key and "@" in answers[email_key] else ""
    used |= {k for k in (phone_key, email_key) if k}
    if existing:
        _fill_missing(existing.person, full, raw_phone, email)  # earlier imports get what they missed
        if answers and not existing.form_answers:
            existing.form_answers = _answers_as_asked(data.get("field_data"))
            existing.save(update_fields=["form_answers"])
        return existing, False
    try:
        phone = people.normalize_phone(raw_phone)
    except ValidationError:
        phone = ""

    person = people.find_duplicates(phone=phone, email=email).first()
    if person is None:
        first, last, _username = people.name_from_handle(full)
        person = Person.objects.create(first_name=first[:80], last_name=last[:80], social_handle=full[:120], phone=phone,
                                       email=email[:254], nationality=nationality_from_phone(phone)[:60], international=True)
    else:
        changed = not person.international  # a Meta lead makes them international (owner, 2026-12-11)
        person.international = True
        if phone and not person.phone:
            person.phone, changed = phone, True
        if email and not person.email:
            person.email, changed = email, True
        if changed:
            person.save()

    platform = (data.get("platform") or "").lower()
    source, _created = LeadSource.objects.get_or_create(name="Instagram ad" if platform == "ig" else "Facebook ad")
    lead = Lead.objects.create(
        person=person, received_at=_received(data.get("created_time")), source=source, external_id=external_id,
        campaign_name=(data.get("campaign_name") or "")[:200], adset_name=(data.get("adset_name") or "")[:200],
        ad_name=(data.get("ad_name") or "")[:200], campaign_id=data.get("campaign_id") or "",
        adset_id=data.get("adset_id") or "", ad_id=data.get("ad_id") or "", form_id=data.get("form_id") or "",
        platform=platform[:10], form_answers=_answers_as_asked(data.get("field_data")),
    )
    other = [f"{k.replace('_', ' ').capitalize()}: {v}" for k, v in answers.items() if v and k not in used]
    if raw_phone and not phone:
        other.append(_("Phone as typed (check it): %(phone)s") % {"phone": raw_phone})
    if other:
        Note.objects.create(person=person, text=_("Answers from the Meta form:") + "\n" + "\n".join(other))
    _flag_if_missed(lead)
    return lead, True


def _flag_if_missed(lead):
    """P2f: a lead that came in while Meta was off (plan or Settings → Features), imported now that it is back: a follow-up asks the
    team to check it first (it may be days old). Once per lead; nothing is sent to the person."""
    from apps.people.models import FollowUp

    if modules.missed("meta", lead.received_at):
        FollowUp.objects.get_or_create(rule_key=f"meta-missed:{lead.pk}", defaults={
            "person": lead.person, "due_on": timezone.localdate(),
            "reason": _("Arrived while Meta was off: check before contacting")[:200]})


def _fill_missing(person, full, raw_phone, email):
    """Only empty fields are filled: anything typed in the CRM is never overwritten."""
    changed = False
    if full and not (person.first_name or person.last_name):
        first, last, _username = people.name_from_handle(full)
        person.first_name, person.last_name = first[:80], last[:80]
        person.social_handle = person.social_handle or full[:120]
        changed = True
    if raw_phone and not person.phone:
        try:
            phone = people.normalize_phone(raw_phone)
        except ValidationError:
            phone = ""
        if phone and not people.find_duplicates(phone=phone, exclude_pk=person.pk).exists():
            person.phone, changed = phone, True
    if email and not person.email:
        person.email, changed = email[:254], True
    if person.phone and not person.nationality:
        person.nationality, changed = nationality_from_phone(person.phone)[:60], True
    if changed:
        person.save()


def remove_old_imports(days=None):
    """Remove leads imported from Meta that are older than the import window AND that nobody has worked on:
    no contact, follow-up, preventiv, visit, payment, cost, document, own note or patient file. Anything touched stays.
    The person goes too when they came only from such a lead. Returns (leads removed, people removed)."""
    from apps.people.models import Note

    days = days or MetaConnection.get().import_days
    cutoff = timezone.now() - timedelta(days=days)
    answers_title = _("Answers from the Meta form:")
    removed_leads = removed_people = 0
    for lead in Lead.all_objects.filter(external_id__startswith="meta:", received_at__lt=cutoff).select_related("person"):
        person = lead.person
        own_notes = Note.all_objects.filter(person=person).exclude(text__startswith=answers_title)
        touched = (hasattr(person, "patient") or own_notes.exists() or person.contacts.exists() or person.follow_ups.exists()
                   or person.quotations.exists() or person.visits.exists() or person.payments.exists()
                   or person.expenses.exists() or person.documents.exists() or lead.stage != Lead.Stage.NEW)
        if touched:
            continue
        with transaction.atomic():
            lead.hard_delete()
            removed_leads += 1
            if not Lead.all_objects.filter(person=person).exists():
                for note in Note.all_objects.filter(person=person):
                    note.hard_delete()
                person.tags.clear()
                person.hard_delete()
                removed_people += 1
    return removed_leads, removed_people


def refill_from_meta():
    """Read every lead again from the switched-on forms and fill in names, phones and emails that are still empty."""
    for form in MetaForm.objects.filter(import_enabled=True):
        form.last_lead_at = None
        form.save()
    return sync_leads()


# ---------- Ad spend ----------

def sync_spend(days=7):
    """Spend per campaign and day for the last `days` days (Meta corrects recent days, so they are re-read)."""
    conn = MetaConnection.get()
    if not (conn.token and conn.ad_account_id and conn.active):
        return None

    def run(conn):
        until = timezone.localdate()
        rows = meta.get_all(f"{conn.ad_account_id}/insights", conn.token, level="campaign", time_increment=1,
                            fields="campaign_id,campaign_name,spend,impressions,clicks,actions,account_currency",
                            time_range={"since": (until - timedelta(days=days)).isoformat(), "until": until.isoformat()})
        for r in rows:
            leads = sum(int(float(a.get("value", 0))) for a in r.get("actions", [])
                        if a.get("action_type") in ("lead", "onsite_conversion.lead_grouped"))
            spend = AdSpend.objects.filter(source=AdSpend.Source.META, campaign_id=r["campaign_id"],
                                           date=r["date_start"]).first() or AdSpend(source=AdSpend.Source.META,
                                                                                   campaign_id=r["campaign_id"],
                                                                                   date=r["date_start"])
            spend.campaign_name = (r.get("campaign_name") or r["campaign_id"])[:200]
            spend.spend = Decimal(str(r.get("spend") or 0))
            spend.currency = r.get("account_currency") if r.get("account_currency") in ("EUR", "ALL") else "EUR"
            spend.impressions, spend.clicks, spend.platform_leads = int(r.get("impressions") or 0), int(r.get("clicks") or 0), leads
            try:
                spend.save()
            except IntegrityError:
                continue
        return len(rows)
    return _record(SyncRun.Kind.SPEND, run)


# ---------- Lead cost and campaigns ----------

def _month(d):
    first = d.replace(day=1)
    return first, (first + timedelta(days=32)).replace(day=1) - timedelta(days=1)


# ---------- Campaign groups and the cost of each lead ----------

def group_for(*texts, groups=None):
    """The first campaign group whose word is in one of the texts (whole word, any capitals), or None ("Other")."""
    groups = list(CampaignGroup.objects.all()) if groups is None else groups
    blob = " ".join(t for t in texts if t)
    for group in groups:
        if any(re.search(rf"(?<!\w){re.escape(w)}(?!\w)", blob, re.IGNORECASE) for w in group.word_list):
            return group
    return None


def lead_group(lead, form_names=None, groups=None):
    form_names = dict(MetaForm.objects.values_list("form_id", "name")) if form_names is None else form_names
    return group_for(lead.campaign_name, lead.adset_name, lead.ad_name, form_names.get(lead.form_id, ""), groups=groups)


def _campaign_key(campaign_id, campaign_name):
    return campaign_id or (f"name:{campaign_name}" if campaign_name else "")


def _share(total, items):
    """Split `total` euros over `items` to the cent; the rounding difference goes on the last one."""
    if not items:
        return {}
    each = (total / len(items)).quantize(Decimal("0.01"))
    out = {item: each for item in items[:-1]}
    out[items[-1]] = total - each * (len(items) - 1)
    return out


def month_costs(first, last):
    """{lead id: euros} for the leads received between `first` and `last` (one month).

    Every euro of that month's ad spend lands on exactly one lead:
    1. a campaign's spend is shared by the leads Meta says came from that campaign;
    2. what is left in a group (spend of its campaigns that have no such leads) is shared by the group's leads that
       came without a campaign name (most leads from forms), so they get a cost too.
    """
    groups = list(CampaignGroup.objects.all())
    form_names = dict(MetaForm.objects.values_list("form_id", "name"))
    spend, spend_group = {}, {}
    for s in AdSpend.objects.filter(date__gte=first, date__lte=last):
        key = _campaign_key(s.campaign_id, s.campaign_name)
        spend[key] = spend.get(key, ZERO) + (s.spend_eur or ZERO)
        spend_group.setdefault(key, group_for(s.campaign_name, groups=groups))
    by_campaign, by_group, costs = {}, {}, {}
    fixed = {g.pk: g.cost_per_lead for g in groups if g.cost_per_lead is not None}
    leads = Lead.all_objects.filter(received_at__date__gte=first, received_at__date__lte=last).order_by("received_at", "pk")
    for lead in leads:
        group = lead_group(lead, form_names, groups)
        if group and group.pk in fixed:  # a fixed price per lead (ads whose spend Meta can't give)
            costs[lead.pk] = fixed[group.pk]
            continue
        key = _campaign_key(lead.campaign_id, lead.campaign_name)
        if key and spend.get(key):
            by_campaign.setdefault(key, []).append(lead.pk)
        else:
            by_group.setdefault(group.pk if group else None, []).append(lead.pk)
    for key, ids in by_campaign.items():
        costs.update(_share(spend[key], ids))
    left = {}
    for key, amount in spend.items():
        if key not in by_campaign and amount and not (spend_group[key] and spend_group[key].pk in fixed):
            group = spend_group[key]
            left[group.pk if group else None] = left.get(group.pk if group else None, ZERO) + amount
    for group_pk, amount in left.items():
        costs.update(_share(amount, by_group.get(group_pk, [])))
    return costs


def _months(dates):
    return sorted({_month(d) for d in dates})


def lead_cost(lead):
    """Euros this lead cost (see month_costs). None when no ad spend can be put on it (e.g. a walk-in)."""
    first, last = _month(timezone.localtime(lead.received_at).date())
    return month_costs(first, last).get(lead.pk)


def person_lead_cost(person):
    leads = list(Lead.all_objects.filter(person=person))
    costs = {}
    for first, last in _months(timezone.localtime(lead.received_at).date() for lead in leads):
        costs.update(month_costs(first, last))
    found = [costs[lead.pk] for lead in leads if lead.pk in costs]
    return sum(found, ZERO) if found else None


def lead_origin(person):
    """Where this person came from, for the patient file: group, campaign (or form), the lead's cost and month."""
    lead = Lead.all_objects.filter(person=person).order_by("received_at").first()
    if lead is None:
        return None
    form_names = dict(MetaForm.objects.values_list("form_id", "name"))
    group = lead_group(lead, form_names)
    campaign = lead.campaign_name or (_("Form: %(name)s") % {"name": form_names[lead.form_id]} if lead.form_id in form_names else "")
    return {"group": group.name if group else _("Other campaigns"), "campaign": campaign, "source": lead.source,
            "cost": lead_cost(lead), "month": lead.received_at}


def origins(person_ids):
    """{person id: (group name, campaign or form)} from each person's first lead, for lists of patients."""
    groups = list(CampaignGroup.objects.all())
    form_names = dict(MetaForm.objects.values_list("form_id", "name"))
    out = {}
    for lead in Lead.all_objects.filter(person_id__in=person_ids).order_by("received_at"):
        if lead.person_id in out:
            continue
        group = lead_group(lead, form_names, groups)
        campaign = lead.campaign_name or form_names.get(lead.form_id, "") or (str(lead.source) if lead.source_id else "")
        out[lead.person_id] = (group.name if group else str(_("Other campaigns")), campaign)
    return out


def lead_costs(start=None, end=None):
    """{person id: euros} for the leads received in the period that have a cost from the ad spend."""
    leads = Lead.all_objects.all()
    if start:
        leads = leads.filter(received_at__date__gte=start, received_at__date__lte=end)
    pairs = list(leads.values_list("pk", "person_id", "received_at"))
    costs, out = {}, {}
    for first, last in _months(timezone.localtime(at).date() for _pk, _person, at in pairs):
        costs.update(month_costs(first, last))
    for pk, person_id, _at in pairs:
        if pk in costs:
            out[person_id] = out.get(person_id, ZERO) + costs[pk]
    return out


def fixed_spend(start=None, end=None):
    """{group: {"before": €, "per_lead": €, "leads": n}} for groups with a fixed cost per lead, in the period:
    the fixed price × every lead of the group, and, apart, the amount spent before the CRM (a past expense, dated the
    day before `counted_from`, counted in totals but never in cost per lead)."""
    from datetime import timedelta as _td

    out = {}
    groups = [g for g in CampaignGroup.objects.all() if g.cost_per_lead is not None]
    if not groups:
        return out
    form_names = dict(MetaForm.objects.values_list("form_id", "name"))
    all_groups = list(CampaignGroup.objects.all())
    for g in groups:
        out[g.pk] = {"group": g, "before": ZERO, "leads": 0, "per_lead": ZERO}
        if g.spent_before and g.counted_from:
            day = g.counted_from - _td(days=1)
            if not start or start <= day <= end:
                out[g.pk]["before"] = g.spent_before
    leads = Lead.all_objects.all()
    if start:
        leads = leads.filter(received_at__date__gte=start, received_at__date__lte=end)
    for lead in leads:
        group = lead_group(lead, form_names, all_groups)
        if group and group.pk in out:
            out[group.pk]["leads"] += 1
    for row in out.values():
        row["per_lead"] = row["group"].cost_per_lead * row["leads"]
    return out


def past_ad_spend(start=None, end=None):
    """Advertising spent before the CRM counted it (e.g. Dream Dental IT's €1,277), in the period."""
    return sum((r["before"] for r in fixed_spend(start, end).values()), ZERO)


def ad_spend_total(start=None, end=None):
    """All advertising in the period: spend read from Meta or typed by hand, plus fixed-price groups."""
    qs = AdSpend.objects.all()
    if start:
        qs = qs.filter(date__gte=start, date__lte=end)
    fixed = [g.pk for g in CampaignGroup.objects.exclude(cost_per_lead=None)]
    groups = list(CampaignGroup.objects.all())
    read = sum((s.spend_eur or ZERO for s in qs
                if not ((g := group_for(s.campaign_name, groups=groups)) and g.pk in fixed)), ZERO)
    return read + sum((r["before"] + r["per_lead"] for r in fixed_spend(start, end).values()), ZERO)


def meta_patients(start=None, end=None):
    """The patients who came from a Meta lead (owner, 2026-12-11: they live on Campaigns, Finances stays everyday
    money): who, from which campaign, when they became a patient, what they paid and still owe. With a period, those
    who became patients in it; newest first."""
    from apps.finance.services import money

    leads = (Lead.objects.exclude(campaign_name="", campaign_id="", form_id="").filter(converted_at__isnull=False,
                                                                                         person__patient__isnull=False)
             .select_related("person").order_by("-converted_at"))
    if start:
        leads = leads.filter(converted_at__date__gte=start, converted_at__date__lte=end)
    rows, seen = [], set()
    for lead in leads:
        if lead.person_id in seen:
            continue
        seen.add(lead.person_id)
        m = money(lead.person)
        rows.append({"person": lead.person, "campaign": lead.campaign_name or lead.form_id, "since": lead.converted_at,
                     "paid": m["paid"], "balance": m["balance"]})
    return rows


def campaigns(start=None, end=None):
    """One row per campaign for the period: spend, Meta's counts, leads in the CRM, patients, costs, money received."""
    from apps.finance.models import Payment

    spends = AdSpend.objects.all()
    leads = Lead.all_objects.exclude(campaign_name="", campaign_id="", form_id="").select_related("person")
    form_names = dict(MetaForm.objects.values_list("form_id", "name"))
    if start:
        spends = spends.filter(date__gte=start, date__lte=end)
        leads = leads.filter(received_at__date__gte=start, received_at__date__lte=end)
    rows = {}

    def row(key, name):
        return rows.setdefault(key, {"name": name, "spend": ZERO, "impressions": 0, "clicks": 0, "platform_leads": 0,
                                     "leads": 0, "patients": 0, "person_ids": set(), "manual": False})

    for s in spends:
        r = row(s.campaign_id or f"name:{s.campaign_name}", s.campaign_name)
        r["spend"] += s.spend_eur or ZERO
        r["impressions"] += s.impressions
        r["clicks"] += s.clicks
        r["platform_leads"] += s.platform_leads
        r["manual"] |= s.source == AdSpend.Source.MANUAL
    for lead in leads:
        if lead.campaign_id or lead.campaign_name:
            r = row(lead.campaign_id or f"name:{lead.campaign_name}", lead.campaign_name or lead.campaign_id)
        else:
            r = row(f"form:{lead.form_id}", _("Form: %(name)s") % {"name": form_names.get(lead.form_id, lead.form_id)})
            r["by_form"] = True
        r["leads"] += 1
        r["person_ids"].add(lead.person_id)
        if lead.converted_at:
            r["patients"] += 1
    groups = list(CampaignGroup.objects.all())
    fixed = fixed_spend(start, end)
    for key, r in list(rows.items()):
        group = group_for(r["name"], groups=groups)
        r["group"] = group.name if group else str(_("Other campaigns"))
        r["group_order"] = group.order if group else 9999
        if group and group.pk in fixed:  # spend comes from the fixed price, never from Meta or hand-typed rows
            g = group
            r["spend"] = g.cost_per_lead * r["leads"]
            r["fixed_cpl"] = g.cost_per_lead
    for f in fixed.values():
        if f["before"]:
            g = f["group"]
            rows[f"before:{g.pk}"] = {"name": _("Before the CRM (until %(date)s)") % {"date": (g.counted_from - timedelta(days=1)).strftime("%d.%m.%Y")},
                                      "past": True,
                                      "spend": f["before"], "impressions": 0, "clicks": 0, "platform_leads": 0, "leads": 0,
                                      "patients": 0, "person_ids": set(), "manual": True, "group": g.name, "group_order": g.order,
                                      "received": ZERO, "cost_per_lead": None, "cost_per_patient": None, "return": None}
    for r in rows.values():
        if "received" in r:  # the "spent before" row is already complete
            continue
        r["received"] = sum((p.signed_eur for p in Payment.objects.filter(person_id__in=r["person_ids"], status=Payment.Status.PAID)), ZERO)
        if r.get("fixed_cpl") is not None:  # a fixed price per lead: every lead costs that, whatever the date
            r["cost_per_lead"] = r["fixed_cpl"] if r["leads"] else None
            r["cost_per_patient"] = (r["fixed_cpl"] * r["leads"] / r["patients"]).quantize(Decimal("0.01")) if r["patients"] else None
        else:
            r["cost_per_lead"] = (r["spend"] / r["leads"]).quantize(Decimal("0.01")) if r["leads"] and r["spend"] else None
            r["cost_per_patient"] = (r["spend"] / r["patients"]).quantize(Decimal("0.01")) if r["patients"] and r["spend"] else None
        r["return"] = (r["received"] / r["spend"]).quantize(Decimal("0.1")) if r["spend"] else None
    ordered = sorted(rows.values(), key=lambda r: (bool(r.get("past")), -r["spend"], -r["leads"]))
    current = [r for r in ordered if not r.get("past")]
    totals = {k: sum((r[k] for r in current), ZERO if k in ("spend", "received") else 0)
              for k in ("spend", "leads", "patients", "received", "impressions", "clicks", "platform_leads")}
    totals["past"] = sum((r["spend"] for r in ordered if r.get("past")), ZERO)  # e.g. Dream Dental IT before the CRM
    totals["with_past"] = totals["spend"] + totals["past"]
    totals["cost_per_lead"] = (totals["spend"] / totals["leads"]).quantize(Decimal("0.01")) if totals["leads"] and totals["spend"] else None
    totals["cost_per_patient"] = (totals["spend"] / totals["patients"]).quantize(Decimal("0.01")) if totals["patients"] and totals["spend"] else None
    return {"rows": ordered, "totals": totals}


def campaign_groups(start=None, end=None):
    """Campaigns added up per group (Dream Dental Deni, Dream Dental IT, other), each with its campaigns under it."""
    data = campaigns(start, end)
    out = {}
    for r in data["rows"]:
        g = out.setdefault(r["group"], {"name": r["group"], "order": r["group_order"], "spend": ZERO, "leads": 0,
                                        "patients": 0, "received": ZERO, "past": ZERO, "campaigns": []})
        if r.get("past"):  # before the CRM: its own line, never in cost per lead
            g["past"] += r["spend"]
        else:
            for k in ("spend", "leads", "patients", "received"):
                g[k] += r[k]
        g["campaigns"].append(r)
    for g in out.values():
        fixed_cpl = next((c.get("fixed_cpl") for c in g["campaigns"] if c.get("fixed_cpl") is not None), None)
        if fixed_cpl is not None:  # e.g. Dream Dental IT: €4 a lead
            g["cost_per_lead"] = fixed_cpl if g["leads"] else None
            g["cost_per_patient"] = (fixed_cpl * g["leads"] / g["patients"]).quantize(Decimal("0.01")) if g["patients"] else None
        else:
            g["cost_per_lead"] = (g["spend"] / g["leads"]).quantize(Decimal("0.01")) if g["leads"] and g["spend"] else None
            g["cost_per_patient"] = (g["spend"] / g["patients"]).quantize(Decimal("0.01")) if g["patients"] and g["spend"] else None
        g["conversion"] = round(g["patients"] * 100 / g["leads"], 1) if g["leads"] else None
        g["return"] = (g["received"] / g["spend"]).quantize(Decimal("0.1")) if g["spend"] else None
        for c in g["campaigns"]:
            c["conversion"] = round(c["patients"] * 100 / c["leads"], 1) if c["leads"] else None
    return sorted(out.values(), key=lambda g: (g["order"], g["name"]))


def month_start(d=None):
    return (d or date.today()).replace(day=1)
