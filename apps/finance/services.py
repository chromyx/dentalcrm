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

def _prefetched(person, name):
    return name in getattr(person, "_prefetched_objects_cache", {})


def with_money(people):
    """Load what `money()` needs for many people in four queries instead of three per person (the Patients list and
    its "Still to pay" sort, KT12 speed). Returns the same list."""
    from django.db.models import Prefetch, prefetch_related_objects

    from apps.quotations.models import QuotationVersion
    from apps.visits.models import Visit

    prefetch_related_objects(people, Prefetch("payments", queryset=Payment.objects.select_related("visit")),
                             Prefetch("visits", queryset=Visit.objects.prefetch_related("items").select_related("quotation_version")))
    accepted = {}
    for version in QuotationVersion.objects.filter(quotation__person__in=people, quotation__archived_at__isnull=True,
                                                   status=QuotationVersion.Status.ACCEPTED).select_related("quotation"):
        accepted.setdefault(version.quotation.person_id, []).append(version)
    for person in people:
        person._accepted_versions = accepted.get(person.pk, [])
    return people


def price(person):
    """What the patient pays, in euros: their visits (done + planned) or, without visits, the accepted preventiv.
    Returns {"total", "done", "source"}; total is None when nothing is agreed yet."""
    all_visits = (list(person.visits.all()) if _prefetched(person, "visits")
                  else list(person.visits.prefetch_related("items").select_related("quotation_version")))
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
    accepted = getattr(person, "_accepted_versions", None)
    if accepted is None:
        accepted = QuotationVersion.objects.filter(quotation__person=person, quotation__archived_at__isnull=True,
                                                   status=QuotationVersion.Status.ACCEPTED)
    for v in accepted:
        options = (v.totals or {}).get("options", [])
        chosen = next((o for o in options if o.get("option_id") == v.accepted_option_id), options[0] if options else None)
        if chosen:
            total += _eur(Decimal(chosen["total"]), v.currency, v.rate_used) or ZERO
            found = True
    return {"total": total if found else None, "done": None, "source": "preventiv" if found else None}


def money(person):
    """Everything for the Money tab: price, paid, balance, what's due for done visits, payments and visit status."""
    payments = list(person.payments.all() if _prefetched(person, "payments") else person.payments.select_related("visit"))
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


def paid_in(start, end):
    """Every payment counted in "Received" for the period, newest first."""
    return _in(Payment.objects.filter(status=Payment.Status.PAID).select_related("person", "visit"), start, end).order_by("-date", "-id")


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


def clinic_overview(period="month", start=None, end=None):
    """The Finances page, the clinic's everyday money (owner, 2026-12-11): key figures for the period, a 12-month
    chart, breakdowns, every patient, who still owes. Advertising and Meta patients are on Campaigns."""
    start, end = period_range(period, start=start, end=end)
    payments = _in(Payment.objects.filter(status=Payment.Status.PAID).select_related("person", "visit__doctor"), start, end)
    expenses = _in(Expense.objects.exclude(status=Expense.Status.CANCELLED).select_related("person"), start, end)
    clinic_costs = list(clinic_costs_in(start, end))

    received = sum((p.signed_eur for p in payments), ZERO)
    costs = sum((e.amount_eur or ZERO for e in expenses), ZERO) + sum((c.amount_eur or ZERO for c in clinic_costs), ZERO)

    by_method, by_doctor = {}, {}
    for p in payments:
        by_method[p.get_method_display()] = by_method.get(p.get_method_display(), ZERO) + p.signed_eur
        doctor = str(p.visit.doctor) if p.visit_id and p.visit.doctor_id else str(_("No doctor"))
        by_doctor[doctor] = by_doctor.get(doctor, ZERO) + p.signed_eur
    cost_groups = {}
    for e in expenses:
        label = e.get_group_display()
        cost_groups[label] = cost_groups.get(label, ZERO) + (e.amount_eur or ZERO)
    for c in clinic_costs:
        if c.amount_eur:
            cost_groups[c.kind] = cost_groups.get(c.kind, ZERO) + c.amount_eur

    from apps.quotations.models import QuotationVersion

    # Every patient with money in the period, plus everyone who still owes (whatever the period).
    from apps.people.models import Person

    ids = {p.person_id for p in payments} | {e.person_id for e in expenses}
    owing_candidates = set(Payment.objects.values_list("person_id", flat=True))
    from apps.visits.models import Visit

    owing_candidates |= set(Visit.objects.values_list("person_id", flat=True))
    owing_candidates |= set(QuotationVersion.objects.filter(status=QuotationVersion.Status.ACCEPTED).values_list("quotation__person_id", flat=True))
    rows, owing, outstanding = [], [], ZERO
    # Per patient: only people who became patients (leads that never came are not listed one by one).
    for person in with_money(list(Person.objects.filter(pk__in=ids | owing_candidates, patient__isnull=False))):
        m = money(person)
        paid_period = sum((p.signed_eur for p in payments if p.person_id == person.pk), ZERO)
        costs_period = sum((e.amount_eur or ZERO for e in expenses if e.person_id == person.pk), ZERO)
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
    # The 12 months in three queries (one per kind of money), each row put into its month here.
    chart_first, chart_last = months[0], (months[-1] + timedelta(days=32)).replace(day=1) - timedelta(days=1)
    by_month = {first: {"received": ZERO, "costs": ZERO} for first in months}
    for p in Payment.objects.filter(date__gte=chart_first, date__lte=chart_last):
        by_month[p.date.replace(day=1)]["received"] += p.signed_eur
    for e in Expense.objects.exclude(status=Expense.Status.CANCELLED).filter(date__gte=chart_first, date__lte=chart_last):
        by_month[e.date.replace(day=1)]["costs"] += e.amount_eur or ZERO
    for c in clinic_costs_in(chart_first, chart_last):
        by_month[c.date.replace(day=1)]["costs"] += c.amount_eur or ZERO
    chart = [{"month": first, **by_month[first]} for first in months]
    top = max([max(c["received"], c["costs"]) for c in chart] + [Decimal("1")])
    for c in chart:
        c["received_pct"] = float(c["received"] * 100 / top)
        c["costs_pct"] = float(c["costs"] * 100 / top)

    return {
        "start": start, "end": end,
        "received": received, "costs": costs, "net": received - costs, "outstanding": outstanding,
        "margin": round(float((received - costs) * 100 / received)) if received > 0 else None,
        "by_method": _shares(by_method), "by_doctor": _shares(by_doctor),
        "cost_groups": _shares(cost_groups), "rows": rows, "owing": owing, "chart": chart,
        "missing_rate": expenses.filter(amount_eur__isnull=True).count() + sum(c.amount_eur is None for c in clinic_costs),
    }


def _shares(amounts):
    """[(label, amount, % of the total)], biggest first, for the breakdown bars."""
    total = sum(amounts.values(), ZERO)
    return [(label, amount, round(float(amount * 100 / total)) if total > 0 else 0)
            for label, amount in sorted(amounts.items(), key=lambda kv: -kv[1])]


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


def work_split(visit):
    """{doctor: part of the visit's money (0..1)}: each doctor gets the part their own treatments are of the visit's
    price (owner, 2026-12-11: Eda pulls 4 teeth, Gelda does 4 fillings on the same visit, each is paid for their own
    work). A visit without priced treatments goes to the visit's doctor; work with no doctor counts for nobody."""
    weights = {}
    for item in visit.items.all():
        if item.done_by is not None:
            weights[item.done_by] = weights.get(item.done_by, ZERO) + item.amount
    total = sum(weights.values(), ZERO)
    if total <= 0:
        return {visit.doctor: Decimal(1)} if visit.doctor else {}
    return {doctor: amount / total for doctor, amount in weights.items() if amount}


def doctors_money(start=None, end=None):
    """What each doctor earned from what patients paid for their treatments, what the clinic paid them, and what one
    doctor owes another, for the period (all time when start is None). Everything stays in its own currency.

    The rules are the clinic's own numbers (Settings → Doctors): a doctor's share % of what patients paid for the
    treatments that doctor did (refunds count negative, payments still expected count nothing; a payment on a visit
    where two doctors worked is split by the price of each one's treatments, see work_split), and the % of that share
    a doctor owes the patient's own doctor (the doctor of the patient's first visit) when treating another doctor's
    patient."""
    from apps.clinic.models import Doctor
    from apps.core.models import ClinicSettings

    from .models import DoctorPayout

    referral = ClinicSettings.get().referral_pct or ZERO
    payments = list(_in(Payment.objects.filter(status=Payment.Status.PAID, visit__isnull=False)
                        .select_related("visit__doctor").prefetch_related("visit__items__doctor"), start, end))
    own = own_doctors({p.person_id for p in payments})
    doctors = {d.pk: d for d in Doctor.objects.all()}
    rows = {pk: {"doctor": d, "patients": set(), "received": {}, "share": {}, "paid": {}, "owes": {}, "owed": {}}
            for pk, d in doctors.items()}
    debts = {}  # (from doctor id, to doctor id) -> {currency: amount}
    for p in payments:
        for doctor, part in work_split(p.visit).items():
            row = rows[doctor.pk]
            signed = (-p.amount if p.kind == Payment.Kind.REFUND else p.amount) * part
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


def doctor_work(doctor, start=None, end=None):
    """The treatments this doctor did on finished visits of the period (their own rows, and the rows of their visits
    that name no other doctor), newest first."""
    from django.db.models import Q

    from apps.visits.models import Visit, VisitItem

    items = (VisitItem.objects.filter(Q(doctor=doctor) | Q(doctor__isnull=True, visit__doctor=doctor),
                                      visit__status=Visit.Status.DONE, visit__archived_at__isnull=True)
             .select_related("visit__person", "visit__doctor").order_by("-visit__date", "-visit_id", "order"))
    return items.filter(visit__date__gte=start, visit__date__lte=end) if start else items
