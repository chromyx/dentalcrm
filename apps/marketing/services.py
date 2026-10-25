"""Connecting to Meta, importing leads, syncing ad spend, and the lead-cost and campaign figures."""

from datetime import date, datetime, timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.people import services as people
from apps.people.models import Lead, LeadSource, Note, Person

from . import meta
from .models import AdSpend, MetaConnection, MetaForm, SyncRun

ZERO = Decimal("0")
LEAD_FIELDS = "id,created_time,field_data,ad_id,ad_name,adset_id,adset_name,campaign_id,campaign_name,form_id,platform"
NAME_KEYS = {"full_name", "nome_completo", "first_name", "last_name", "nome", "cognome"}
PHONE_KEYS = {"phone_number", "phone", "numero_di_telefono", "telefono"}
EMAIL_KEYS = {"email", "e-mail"}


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


def _page_token(conn):
    return meta.get(conn.page_id, conn.token, fields="access_token")["access_token"]


def refresh_forms():
    """Fetch the page's lead forms. New forms are imported by default; switched-off forms stay off."""
    def run(conn):
        forms = meta.get_all(f"{conn.page_id}/leadgen_forms", _page_token(conn), fields="id,name,status")
        for f in forms:
            MetaForm.objects.update_or_create(form_id=f["id"], defaults={"name": f.get("name", f["id"])[:200],
                                                                          "status": f.get("status", "")[:20]})
        return len(forms)
    return _record(SyncRun.Kind.FORMS, run)


# ---------- Leads ----------

def sync_leads():
    """Import new leads from every switched-on form. Safe to run as often as wanted: each lead is imported once."""
    conn = MetaConnection.get()
    if not (conn.is_connected and conn.active):
        return None

    def run(conn):
        page_token, count = _page_token(conn), 0
        for form in MetaForm.objects.filter(import_enabled=True):
            params = {"fields": LEAD_FIELDS, "limit": 100}
            if form.last_lead_at:
                params["filtering"] = [{"field": "time_created", "operator": "GREATER_THAN",
                                        "value": int(form.last_lead_at.timestamp()) - 60}]
            for data in meta.get_all(f"{form.form_id}/leads", page_token, **params):
                lead, created = import_lead(data)
                count += created
                if lead and (form.last_lead_at is None or lead.received_at > form.last_lead_at):
                    form.last_lead_at = lead.received_at
            form.save()
        return count
    return _record(SyncRun.Kind.LEADS, run)


def _answers(field_data):
    return {(f.get("name") or "").strip().lower(): ", ".join(v for v in f.get("values", []) if v).strip()
            for f in field_data or []}


def _received(text):
    try:
        return datetime.strptime(text, "%Y-%m-%dT%H:%M:%S%z")
    except (TypeError, ValueError):
        return timezone.now()


@transaction.atomic
def import_lead(data):
    """One lead from Meta -> (Lead, created). The same Meta lead is never imported twice. A known phone or email
    joins the existing person (a returning contact) instead of creating a duplicate."""
    external_id = f"meta:{data['id']}"
    existing = Lead.all_objects.filter(external_id=external_id).first()
    if existing:
        return existing, False
    answers = _answers(data.get("field_data"))
    full = answers.get("full_name") or answers.get("nome_completo") or " ".join(
        x for x in (answers.get("first_name") or answers.get("nome"), answers.get("last_name") or answers.get("cognome")) if x)
    raw_phone = next((answers[k] for k in PHONE_KEYS if answers.get(k)), "")
    email = next((answers[k] for k in EMAIL_KEYS if answers.get(k)), "")
    try:
        phone = people.normalize_phone(raw_phone)
    except ValidationError:
        phone = ""

    person = people.find_duplicates(phone=phone, email=email).first()
    if person is None:
        first, last, _username = people.name_from_handle(full)
        person = Person.objects.create(first_name=first[:80], last_name=last[:80], social_handle=full[:120], phone=phone,
                                       email=email[:254])
    else:
        changed = False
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
        platform=platform[:10],
    )
    other = [f"{k.replace('_', ' ').capitalize()}: {v}" for k, v in answers.items()
             if v and k not in NAME_KEYS | PHONE_KEYS | EMAIL_KEYS]
    if raw_phone and not phone:
        other.append(_("Phone as typed (check it): %(phone)s") % {"phone": raw_phone})
    if other:
        Note.objects.create(person=person, text=_("Answers from the Meta form:") + "\n" + "\n".join(other))
    return lead, True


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


def _campaign_q(lead):
    return Q(campaign_id=lead.campaign_id) if lead.campaign_id else Q(campaign_name=lead.campaign_name)


def lead_cost(lead):
    """Euros this lead cost: its campaign's spend in the lead's month ÷ the campaign's leads that month.
    None when there is no spend for the campaign (e.g. a lead that didn't come from an ad)."""
    if not (lead.campaign_id or lead.campaign_name):
        return None
    first, last = _month(timezone.localtime(lead.received_at).date())
    spend = sum((s.spend_eur or ZERO for s in AdSpend.objects.filter(_campaign_q(lead), date__gte=first, date__lte=last)), ZERO)
    if not spend:
        return None
    count = Lead.all_objects.filter(_campaign_q(lead), received_at__date__gte=first, received_at__date__lte=last).count()
    return (spend / max(count, 1)).quantize(Decimal("0.01"))


def person_lead_cost(person):
    costs = [c for c in (lead_cost(lead) for lead in Lead.all_objects.filter(person=person)) if c is not None]
    return sum(costs, ZERO) if costs else None


def ad_spend_total(start=None, end=None):
    qs = AdSpend.objects.all()
    if start:
        qs = qs.filter(date__gte=start, date__lte=end)
    return sum((s.spend_eur or ZERO for s in qs), ZERO)


def campaigns(start=None, end=None):
    """One row per campaign for the period: spend, Meta's counts, leads in the CRM, patients, costs, money received."""
    from apps.finance.models import Payment

    spends = AdSpend.objects.all()
    leads = Lead.all_objects.exclude(campaign_name="", campaign_id="").select_related("person")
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
        r = row(lead.campaign_id or f"name:{lead.campaign_name}", lead.campaign_name or lead.campaign_id)
        r["leads"] += 1
        r["person_ids"].add(lead.person_id)
        if lead.converted_at:
            r["patients"] += 1
    for r in rows.values():
        r["received"] = sum((p.signed_eur for p in Payment.objects.filter(person_id__in=r["person_ids"])), ZERO)
        r["cost_per_lead"] = (r["spend"] / r["leads"]).quantize(Decimal("0.01")) if r["leads"] and r["spend"] else None
        r["cost_per_patient"] = (r["spend"] / r["patients"]).quantize(Decimal("0.01")) if r["patients"] and r["spend"] else None
        r["return"] = (r["received"] / r["spend"]).quantize(Decimal("0.1")) if r["spend"] else None
    ordered = sorted(rows.values(), key=lambda r: (-r["spend"], -r["leads"]))
    totals = {k: sum((r[k] for r in ordered), ZERO if k in ("spend", "received") else 0)
              for k in ("spend", "leads", "patients", "received", "impressions", "clicks", "platform_leads")}
    totals["cost_per_lead"] = (totals["spend"] / totals["leads"]).quantize(Decimal("0.01")) if totals["leads"] and totals["spend"] else None
    totals["cost_per_patient"] = (totals["spend"] / totals["patients"]).quantize(Decimal("0.01")) if totals["patients"] and totals["spend"] else None
    return {"rows": ordered, "totals": totals}


def month_start(d=None):
    return (d or date.today()).replace(day=1)
