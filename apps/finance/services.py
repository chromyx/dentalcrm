"""Money summaries: per patient (the Money tab) and for the whole clinic (the Finances page).

Everything is compared in euros using the values frozen on each payment and cost. Amounts in lek are shown in lek
where they were entered, and counted in euros with the rate of their day. Cancelled costs and archived records
are never counted.
"""

import csv
import io
from datetime import date, timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from .models import ClinicCost, Expense, Payment, to_eur

ZERO = Decimal("0")
PERIODS = [("month", _("This month")), ("last_month", _("Last month")), ("quarter", _("This quarter")),
           ("year", _("This year")), ("all", _("All time"))]
PARTS = [("all", _("All")), ("klinika", _("Klinika")), ("meta", _("Meta"))]


def summary(person):
    """Cost totals per group and currency for one patient, the lead cost (from the ad spend) included:
    [{"group": "travel", "label": "Travel and stay", "totals": {"EUR": Decimal, ...}}, ...] in a fixed order."""
    from apps.marketing.services import person_lead_cost

    lead_cost = person_lead_cost(person)
    return _by_group(Expense.objects.filter(person=person), extra={"acquisition": lead_cost} if lead_cost else None)


def _by_group(expenses, extra=None):
    totals = {group: {"EUR": amount} for group, amount in (extra or {}).items()}
    for e in expenses.exclude(status=Expense.Status.CANCELLED):
        group = totals.setdefault(e.group, {})
        group[e.currency] = group.get(e.currency, ZERO) + e.amount
    return [{"group": g.value, "label": g.label, "totals": totals[g.value]} for g in Expense.Group if g.value in totals]


def _eur(amount, currency, rate=None):
    try:
        return to_eur(amount, currency, rate)[0]
    except ValidationError:
        return None


# ---------- One patient ----------

def price(person):
    """What the patient pays, in euros: their visits (done + planned) or, without visits, the accepted preventiv.
    Returns {"total", "done", "source"}; total is None when nothing is agreed yet."""
    all_visits = list(person.visits.prefetch_related("items").select_related("quotation_version"))
    visits = [v for v in all_visits if v.items.all() or v.share is not None]
    if visits:
        total = done = ZERO
        counted = set()
        for v in visits:
            if v.items.all():  # a visit made before 2026-10-26: its own rows
                value = _eur(v.total, v.currency) or ZERO
                total += value
            else:  # linked to a preventiv: its full price once, half per visit
                version = v.quotation_version
                if version.pk not in counted:
                    counted.add(version.pk)
                    total += _eur(v.preventiv_total, version.currency, version.rate_used) or ZERO
                value = _eur(v.share, version.currency, version.rate_used) or ZERO
            done += value if v.status == v.Status.DONE else ZERO
        return {"total": total, "done": done, "source": "visits"}
    from apps.quotations.models import QuotationVersion

    total, found = ZERO, False
    for v in QuotationVersion.objects.filter(quotation__person=person, quotation__archived_at__isnull=True,
                                             status=QuotationVersion.Status.ACCEPTED):
        options = (v.totals or {}).get("options", [])
        chosen = next((o for o in options if o.get("option_id") == v.accepted_option_id), options[0] if options else None)
        if chosen:
            total += _eur(Decimal(chosen["total"]), v.currency, v.rate_used) or ZERO
            found = True
    return {"total": total if found else None, "done": None, "source": "preventiv" if found else None}


def money(person):
    """Everything for the Money tab: price, paid, balance, what's due for done visits, payments and visit status."""
    payments = list(person.payments.select_related("visit"))
    paid = sum((p.signed_eur for p in payments), ZERO)
    expected = [p for p in payments if p.status == Payment.Status.EXPECTED]
    agreed = price(person)
    balance = agreed["total"] - paid if agreed["total"] is not None else None
    due_now = max(agreed["done"] - paid, ZERO) if agreed["done"] is not None else None
    credit = -balance if balance is not None and balance < 0 else None  # paid more than the price so far
    return {"price": agreed, "paid": paid, "balance": balance, "credit": credit, "due_now": due_now, "payments": payments,
            "expected": expected, "expected_total": sum((p.amount_eur or ZERO for p in expected), ZERO)}


def visit_payments(person):
    """{visit id: paid euros} for the paid / still due line on each visit."""
    paid = {}
    for p in person.payments.exclude(visit=None):
        paid[p.visit_id] = paid.get(p.visit_id, ZERO) + p.signed_eur
    return paid


# ---------- The clinic ----------

def period_range(period, today=None, start=None, end=None):
    """(first day, last day) of the period; (None, None) for all time; "custom" uses start and end."""
    today = today or timezone.localdate()
    if period == "custom" and start and end:
        return min(start, end), max(start, end)
    if period == "last_month":
        last = today.replace(day=1) - timedelta(days=1)
        return last.replace(day=1), last
    if period == "quarter":
        first_month = 3 * ((today.month - 1) // 3) + 1
        first = date(today.year, first_month, 1)
        nxt = date(today.year + (first_month + 3 > 12), (first_month + 2) % 12 + 1, 1)
        return first, nxt - timedelta(days=1)
    if period == "year":
        return date(today.year, 1, 1), date(today.year, 12, 31)
    if period == "all":
        return None, None
    first = today.replace(day=1)
    return first, (first + timedelta(days=32)).replace(day=1) - timedelta(days=1)


def paid_in(start, end, part="all"):
    """Every payment counted in "Received" for the period, newest first."""
    return _for_part(_in(Payment.objects.filter(status=Payment.Status.PAID).select_related("person", "visit"), start, end),
                     part).order_by("-date", "-id")


def _for_part(qs, part, prefix="person__"):
    """Only the local patients' rows (Klinika) or the international ones' (Meta); "all" keeps everything."""
    return qs.filter(**{f"{prefix}international": part == "meta"}) if part in ("klinika", "meta") else qs


def clinic_costs_in(start, end):
    return _in(ClinicCost.objects.all(), start, end)


def _in(qs, start, end):
    return qs.filter(date__gte=start, date__lte=end) if start else qs


def _months_back(last_day, count=12):
    """The first day of each of the `count` months ending with the month of last_day, oldest first."""
    year, month = last_day.year, last_day.month
    months = []
    for _ in range(count):
        months.append(date(year, month, 1))
        year, month = (year - 1, 12) if month == 1 else (year, month - 1)
    return list(reversed(months))


def clinic_overview(period="month", start=None, end=None, part="all"):
    """The Finances page: key figures for the period, a 12-month chart, breakdowns, every patient, who still owes.
    part "klinika" counts only local patients, "meta" only international ones and all the advertising; clinic costs
    count where they belong, a shared one split by ClinicSettings.klinika_share."""
    from apps.core.models import ClinicSettings
    from apps.marketing.services import ad_spend_total, past_ad_spend

    start, end = period_range(period, start=start, end=end)
    payments = _for_part(_in(Payment.objects.filter(status=Payment.Status.PAID).select_related("person", "visit__doctor"),
                             start, end), part)
    expenses = _for_part(_in(Expense.objects.exclude(status=Expense.Status.CANCELLED).select_related("person"), start, end), part)
    share = ClinicSettings.get().klinika_share
    clinic_costs = list(clinic_costs_in(start, end))

    received = sum((p.signed_eur for p in payments), ZERO)
    advertising = ad_spend_total(start, end) if part != "klinika" else ZERO
    costs = (sum((e.amount_eur or ZERO for e in expenses), ZERO) + advertising
             + sum((c.share_eur(part, share) for c in clinic_costs), ZERO))

    by_method, by_doctor = {}, {}
    for p in payments:
        by_method[p.get_method_display()] = by_method.get(p.get_method_display(), ZERO) + p.signed_eur
        doctor = str(p.visit.doctor) if p.visit_id and p.visit.doctor_id else str(_("No doctor"))
        by_doctor[doctor] = by_doctor.get(doctor, ZERO) + p.signed_eur
    by_source = {}
    first_source = _first_sources({p.person_id for p in payments})
    for p in payments:
        label = first_source.get(p.person_id) or str(_("No lead source"))
        by_source[label] = by_source.get(label, ZERO) + p.signed_eur

    past = past_ad_spend(start, end) if part != "klinika" else ZERO
    cost_groups = {str(_("Advertising (Meta and others)")): advertising - past} if advertising - past else {}
    if past:
        cost_groups[str(_("Advertising before the CRM"))] = past
    for e in expenses:
        label = e.get_group_display()
        cost_groups[label] = cost_groups.get(label, ZERO) + (e.amount_eur or ZERO)
    for c in clinic_costs:
        if c.share_eur(part, share):
            cost_groups[c.kind] = cost_groups.get(c.kind, ZERO) + c.share_eur(part, share)

    from apps.quotations.models import QuotationVersion

    # Every patient with money in the period, plus everyone who still owes (whatever the period).
    from apps.people.models import Person

    ids = {p.person_id for p in payments} | {e.person_id for e in expenses}
    owing_candidates = set(Payment.objects.values_list("person_id", flat=True))
    from apps.visits.models import Visit

    owing_candidates |= set(Visit.objects.values_list("person_id", flat=True))
    owing_candidates |= set(QuotationVersion.objects.filter(status=QuotationVersion.Status.ACCEPTED).values_list("quotation__person_id", flat=True))
    from apps.marketing.services import lead_costs

    lead_costs = lead_costs(start, end)  # each patient's share of the ad spend (already in the clinic's costs once)
    ids |= set(lead_costs)
    rows, owing, outstanding = [], [], ZERO
    # Per patient: only people who became patients (leads that never came are not listed one by one).
    for person in _for_part(Person.objects.filter(pk__in=ids | owing_candidates, patient__isnull=False), part, ""):
        m = money(person)
        paid_period = sum((p.signed_eur for p in payments if p.person_id == person.pk), ZERO)
        costs_period = sum((e.amount_eur or ZERO for e in expenses if e.person_id == person.pk), ZERO) + lead_costs.get(person.pk, ZERO)
        if m["balance"] and m["balance"] > 0:
            outstanding += m["balance"]
            owing.append({"person": person, "balance": m["balance"], "price": m["price"]["total"], "paid": m["paid"]})
        if person.pk in ids:
            rows.append({"person": person, "price": m["price"]["total"], "paid_total": m["paid"], "balance": m["balance"],
                         "credit": m["credit"],
                         "paid": paid_period, "costs": costs_period, "net": paid_period - costs_period})
    rows.sort(key=lambda r: -r["paid"])
    owing.sort(key=lambda r: -r["balance"])

    chart_end = end or timezone.localdate()
    months = _months_back(chart_end)
    chart = []
    for first in months:
        last = (first + timedelta(days=32)).replace(day=1) - timedelta(days=1)
        chart.append({
            "month": first,
            "received": sum((p.signed_eur for p in _for_part(Payment.objects.filter(date__gte=first, date__lte=last), part)), ZERO),
            "costs": sum((e.amount_eur or ZERO for e in _for_part(Expense.objects.exclude(status=Expense.Status.CANCELLED)
                                                                  .filter(date__gte=first, date__lte=last), part)), ZERO)
                     + (ad_spend_total(first, last) if part != "klinika" else ZERO)
                     + sum((c.share_eur(part, share) for c in clinic_costs_in(first, last)), ZERO),
        })
    top = max([max(c["received"], c["costs"]) for c in chart] + [Decimal("1")])
    for c in chart:
        c["received_pct"] = float(c["received"] * 100 / top)
        c["costs_pct"] = float(c["costs"] * 100 / top)

    return {
        "start": start, "end": end,
        "received": received, "costs": costs, "net": received - costs, "outstanding": outstanding,
        "margin": round(float((received - costs) * 100 / received)) if received > 0 else None,
        "by_method": _shares(by_method), "by_source": _shares(by_source), "by_doctor": _shares(by_doctor),
        "cost_groups": _shares(cost_groups), "rows": rows, "owing": owing, "chart": chart, "advertising": advertising,
        "balance": _balance(payments, expenses, advertising, clinic_costs, share), "part": part,
        "missing_rate": expenses.filter(amount_eur__isnull=True).count() + sum(c.amount_eur is None for c in clinic_costs),
    }


def _balance(payments, expenses, advertising, clinic_costs=(), share=50):
    """Meta (international) patients vs Klinika (local) patients, for the period: who, what came in, what they cost and
    what is left. All advertising is the Meta patients' cost. The patient's Local / International mark decides
    (owner, 2026-12-11: Meta leads are international, everyone else local)."""
    from apps.people.models import Person

    ids = {p.person_id for p in payments} | {e.person_id for e in expenses}
    meta = set(Person.all_objects.filter(pk__in=ids, international=True).values_list("pk", flat=True))
    groups = {key: {"key": key, "label": label, "people": set(), "received": ZERO, "costs": ZERO}
              for key, label in (("meta", _("Meta patients")), ("klinika", _("Klinika patients")))}

    def group(person_id):
        return groups["meta" if person_id in meta else "klinika"]

    for p in payments:
        g = group(p.person_id)
        g["received"] += p.signed_eur
        g["people"].add(p.person_id)
    for e in expenses:
        g = group(e.person_id)
        g["costs"] += e.amount_eur or ZERO
        g["people"].add(e.person_id)
    groups["meta"]["costs"] += advertising
    for key in groups:
        groups[key]["costs"] += sum((c.share_eur(key, share) for c in clinic_costs), ZERO)
    return [{**g, "people": len(g["people"]), "net": g["received"] - g["costs"]} for g in groups.values()]


def _shares(amounts):
    """[(label, amount, % of the total)], biggest first, for the breakdown bars."""
    total = sum(amounts.values(), ZERO)
    return [(label, amount, round(float(amount * 100 / total)) if total > 0 else 0)
            for label, amount in sorted(amounts.items(), key=lambda kv: -kv[1])]


def _first_sources(person_ids):
    from apps.people.models import Lead

    sources = {}
    for lead in Lead.all_objects.filter(person_id__in=person_ids).select_related("source").order_by("received_at"):
        sources.setdefault(lead.person_id, str(lead.source) if lead.source else None)
    return sources


def export_csv(start, end):
    """Every payment and cost of the period, one per line, for Excel. Formula-like text is neutralised."""
    buf = io.StringIO()
    buf.write("﻿")  # so Excel opens accents correctly
    writer = csv.writer(buf, delimiter=";")
    writer.writerow(["date", "type", "patient", "detail", "amount", "currency", "value_eur"])

    def safe(text):
        text = str(text or "")
        return "'" + text if text[:1] in ("=", "+", "-", "@") else text

    for p in _in(Payment.objects.filter(status=Payment.Status.PAID).select_related("person"), start, end).order_by("date", "id"):
        writer.writerow([p.date.isoformat(), p.get_kind_display(), safe(p.person.display_name), safe(p.get_method_display()),
                         f"{p.amount:.2f}", p.currency, f"{p.signed_eur:.2f}"])
    for e in _in(Expense.objects.exclude(status=Expense.Status.CANCELLED).select_related("person"), start, end).order_by("date", "id"):
        writer.writerow([e.date.isoformat(), str(_("Cost")), safe(e.person.display_name),
                         safe(f"{e.get_category_display()} {e.description}".strip()), f"{e.amount:.2f}", e.currency,
                         f"-{e.amount_eur:.2f}" if e.amount_eur is not None else ""])
    for c in clinic_costs_in(start, end).order_by("date", "id"):
        writer.writerow([c.date.isoformat(), str(_("Clinic cost")), "", safe(f"{c.kind} {c.description}".strip()),
                         f"{c.amount:.2f}", c.currency, f"-{c.amount_eur:.2f}" if c.amount_eur is not None else ""])
    from apps.marketing.models import AdSpend

    spends = AdSpend.objects.all()
    if start:
        spends = spends.filter(date__gte=start, date__lte=end)
    for s in spends.order_by("date", "campaign_name"):
        writer.writerow([s.date.isoformat(), str(_("Advertising")), "", safe(s.campaign_name), f"{s.spend:.2f}", s.currency,
                         f"-{s.spend_eur:.2f}" if s.spend_eur is not None else ""])
    return buf.getvalue()


# ---------- Doctors' money (Finances → Doctors) ----------

CENT = Decimal("0.01")


def _add(totals, currency, amount):
    totals[currency] = totals.get(currency, ZERO) + amount


def _rounded(totals):
    """{currency: amount} without zeros, rounded to the cent; currencies are never added together."""
    return {cur: amount.quantize(CENT) for cur, amount in sorted(totals.items()) if amount.quantize(CENT)}


def own_doctors(person_ids):
    """{person id: doctor id} — a patient's own doctor is the doctor of their first visit that has one."""
    from apps.visits.models import Visit

    own = {}
    for person_id, doctor_id in (Visit.objects.filter(person_id__in=person_ids, doctor__isnull=False)
                                 .order_by("person_id", "date", "pk").values_list("person_id", "doctor_id")):
        own.setdefault(person_id, doctor_id)
    return own


def doctors_money(start=None, end=None):
    """What each doctor earned from what patients paid for their treatments, what the clinic paid them, and what one
    doctor owes another, for the period (all time when start is None). Everything stays in its own currency.

    The rules are the clinic's own numbers (Settings → Doctors): a doctor's share % of what patients paid for that
    doctor's visits (refunds count negative, payments still expected count nothing), and the % of that share a doctor
    owes the patient's own doctor (the doctor of the patient's first visit) when treating another doctor's patient."""
    from apps.clinic.models import Doctor
    from apps.core.models import ClinicSettings

    from .models import DoctorPayout

    referral = ClinicSettings.get().referral_pct or ZERO
    payments = list(_in(Payment.objects.filter(status=Payment.Status.PAID, visit__doctor__isnull=False)
                        .select_related("visit__doctor"), start, end))
    own = own_doctors({p.person_id for p in payments})
    doctors = {d.pk: d for d in Doctor.objects.all()}
    rows = {pk: {"doctor": d, "patients": set(), "received": {}, "share": {}, "paid": {}, "owes": {}, "owed": {}}
            for pk, d in doctors.items()}
    debts = {}  # (from doctor id, to doctor id) -> {currency: amount}
    for p in payments:
        doctor = p.visit.doctor
        row = rows[doctor.pk]
        signed = -p.amount if p.kind == Payment.Kind.REFUND else p.amount
        row["patients"].add(p.person_id)
        _add(row["received"], p.currency, signed)
        if doctor.share_pct is None:
            continue
        share = signed * doctor.share_pct / 100
        _add(row["share"], p.currency, share)
        owner = own.get(p.person_id)
        if referral and owner and owner != doctor.pk:
            _add(debts.setdefault((doctor.pk, owner), {}), p.currency, share * referral / 100)
    for payout in _in(DoctorPayout.objects.all(), start, end):
        if payout.from_doctor_id is None:
            _add(rows[payout.to_doctor_id]["paid"], payout.currency, payout.amount)
        else:  # one doctor paid another: it settles what the payer owed
            _add(debts.setdefault((payout.from_doctor_id, payout.to_doctor_id), {}), payout.currency, -payout.amount)

    net = {}  # A owes B and B owes A: only the difference is owed
    for (a, b), amounts in debts.items():
        for cur, amount in amounts.items():
            key, sign = ((a, b), 1) if a < b else ((b, a), -1)
            _add(net.setdefault(key, {}), cur, sign * amount)
    owing = []
    for (a, b), amounts in net.items():
        for cur, amount in amounts.items():
            debtor, creditor, amount = (a, b, amount) if amount > 0 else (b, a, -amount)
            if amount.quantize(CENT):
                owing.append({"from": doctors[debtor], "to": doctors[creditor], "amount": amount.quantize(CENT),
                              "currency": cur})
                _add(rows[debtor]["owes"], cur, amount)
                _add(rows[creditor]["owed"], cur, amount)
    result = []
    for row in rows.values():
        if not (row["received"] or row["paid"] or row["owes"] or row["owed"]) and not row["doctor"].active:
            continue
        still = dict(row["share"])
        for cur, amount in row["paid"].items():
            _add(still, cur, -amount)
        result.append({"doctor": row["doctor"], "pct": row["doctor"].share_pct, "patients": len(row["patients"]),
                       "received": _rounded(row["received"]), "share": _rounded(row["share"]),
                       "paid": _rounded(row["paid"]), "still": _rounded(still),
                       "owes": _rounded(row["owes"]), "owed": _rounded(row["owed"])})
    result.sort(key=lambda r: (r["doctor"].order, r["doctor"].name))
    return {"rows": result, "owing": sorted(owing, key=lambda o: (o["from"].name, o["to"].name, o["currency"])),
            "referral": referral, "missing_pct": [r["doctor"] for r in result if r["pct"] is None and r["received"]]}
