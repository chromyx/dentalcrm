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

def price(person):
    """What the patient pays, in euros: their visits (done + planned) or, without visits, the accepted preventiv.
    Returns {"total", "done", "source"}; total is None when nothing is agreed yet."""
    all_visits = list(person.visits.prefetch_related("items").select_related("quotation_version"))
    visits = [v for v in all_visits if v.items.all() or v.share is not None]
    if visits:
        total = done = ZERO
        counted = set()
        for v in visits:
            if not v.is_priced:  # work recorded, no total yet: never money owed or paid
                continue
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


def paid_on(visit):
    """Paid at this visit, in the currency it is priced in (refunds taken off)."""
    total, currency = ZERO, visit.amount_currency
    for p in visit.payments.all():
        if p.status == Payment.Status.PAID and p.currency == currency:
            total += -p.amount if p.kind == Payment.Kind.REFUND else p.amount
    return total


def visit_money(visit):
    """The money side of one visit, in its own currency (Klinika v2): status awaiting | free | unpaid | partial | paid,
    or none (an appointment with nothing to pay on it yet), total, paid and what is left. A visit awaiting pricing has
    no total and owes nothing yet. A visit planned from a preventiv is worth its share of it."""
    paid = paid_on(visit)
    if not visit.is_priced:
        return {"status": "awaiting", "total": None, "paid": paid, "remaining": None}
    if visit.pricing == visit.Pricing.FREE:
        return {"status": "free", "total": ZERO, "paid": paid, "remaining": ZERO}
    if not visit.has_items and visit.share is None:
        return {"status": "none", "total": None, "paid": paid, "remaining": None}
    total = visit.amount
    remaining = max(total - paid, ZERO)
    return {"status": "paid" if not remaining else ("partial" if paid > 0 else "unpaid"),
            "total": total, "paid": paid, "remaining": remaining}


def visits_summary(visits):
    """The strip on top of the patient's visits: per currency (never mixed) the confirmed totals, paid and left, and how
    many visits still wait for their price. Visits awaiting pricing never count as money."""
    per, awaiting = {}, 0
    for v in visits:
        m = v.money
        if m["status"] == "awaiting":
            awaiting += 1
        if m["total"] is None:
            continue
        row = per.setdefault(v.amount_currency, {"total": ZERO, "paid": ZERO, "remaining": ZERO})
        row["total"] += m["total"]
        row["paid"] += m["paid"]
        row["remaining"] += m["remaining"]
    return {"currencies": sorted(per.items()), "awaiting": awaiting, "owes": any(r["remaining"] for r in per.values())}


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
    for person in Person.objects.filter(pk__in=ids | owing_candidates, patient__isnull=False):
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
    chart = []
    for first in months:
        last = (first + timedelta(days=32)).replace(day=1) - timedelta(days=1)
        chart.append({
            "month": first,
            "received": sum((p.signed_eur for p in Payment.objects.filter(date__gte=first, date__lte=last)), ZERO),
            "costs": sum((e.amount_eur or ZERO for e in Expense.objects.exclude(status=Expense.Status.CANCELLED)
                          .filter(date__gte=first, date__lte=last)), ZERO)
                     + sum((c.amount_eur or ZERO for c in clinic_costs_in(first, last)), ZERO),
        })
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


def split_amount(amount, parts, currency):
    """{doctor: amount} for one payment shared by parts (0..1 each, from work_split): whole lek and euro cents only,
    nothing lost or made up. Each doctor gets their part rounded down; the units left go one by one to the largest
    remainders (ties: the doctor added first, a rule that never changes, A9). A refund gives back the same parts.
    What the parts leave (taxi, hotel… when they add up to less than 1) stays with the clinic."""
    from decimal import ROUND_DOWN, ROUND_HALF_UP

    step = Decimal("1") if currency == "ALL" else CENT
    sign, amount = (-1 if amount < 0 else 1), abs(amount)
    order = sorted(parts, key=lambda d: getattr(d, "pk", 0))
    target = (amount * sum(parts.values(), ZERO)).quantize(step, rounding=ROUND_HALF_UP)
    exact = {d: amount * parts[d] for d in order}
    shares = {d: exact[d].quantize(step, rounding=ROUND_DOWN) for d in order}
    left = target - sum(shares.values(), ZERO)
    for d in sorted(order, key=lambda d: exact[d] - shares[d], reverse=True):  # stable: ties keep that order
        if left < step:
            break
        shares[d] += step
        left -= step
    return {d: sign * a for d, a in shares.items()}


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
    work). A visit without priced treatments goes to the visit's doctor; work with no doctor counts for nobody; the
    part paid for other costs (taxi, hotel…, owner 2026-12-12) stays with the clinic."""
    weights, extras = {}, ZERO
    for item in visit.items.all():
        if item.is_extra:
            extras += item.amount
        elif item.done_by is not None and visit.agreed_total is None:
            weights[item.done_by] = weights.get(item.done_by, ZERO) + item.amount
    if visit.agreed_total is not None:  # one price for all the treatments: one doctor takes it, several share it as set
        workers = {i.done_by for i in visit.items.all() if not i.is_extra and i.done_by is not None} or {visit.doctor} - {None}
        if len(workers) == 1:
            weights = {workers.pop(): visit.agreed_total}
        else:
            weights = {s.doctor: s.amount for s in visit.doctor_shares.all()}
    total = sum(weights.values(), ZERO)
    if total <= 0:
        return {visit.doctor: Decimal(1)} if visit.doctor and not extras else {}
    return {doctor: amount / (total + extras) for doctor, amount in weights.items() if amount}


def doctors_money(start=None, end=None):
    """What each doctor earned, what the clinic paid them, and what one doctor owes another, for the period (all time
    when start is None). Everything stays in its own currency (owner, 2026-12-12, no share %):
    - a doctor earns what patients paid for the treatments that doctor did (refunds count negative, payments still
      expected count nothing; a payment on a visit where two doctors worked is split by the price of each one's
      treatments, see work_split);
    - a doctor who works on another doctor's patient (the patient's own doctor is the doctor of their first visit)
      owes that doctor the % set on the patient (Person.referral_pct) of what the patient paid for that work."""
    from apps.clinic.models import Doctor

    from .models import DoctorPayout

    # Every payment of all time, oldest first (A9): a doctor's money is the split of all that was paid on the visit so
    # far, and each payment gets the difference it makes. So 501 + 501 on a 501 treatment + 501 taxi gives the doctor
    # 501 (not 251 + 251), and a refund in a later month takes back exactly what was given.
    payments = list(Payment.objects.filter(status=Payment.Status.PAID, visit__isnull=False)
                    .select_related("visit__doctor", "person").prefetch_related("visit__items__doctor",
                                                                                "visit__doctor_shares__doctor")
                    .order_by("date", "pk"))
    own = own_doctors({p.person_id for p in payments})
    doctors = {d.pk: d for d in Doctor.objects.all()}
    rows = {pk: {"doctor": d, "patients": set(), "received": {}, "paid": {}, "owes": {}, "owed": {}}
            for pk, d in doctors.items()}
    debts = {}  # (from doctor id, to doctor id) -> {currency: amount}
    from apps.quotations.totals import rnd

    splits, so_far = {}, {}  # visit id -> work_split; (visit id, currency) -> (paid so far, {doctor: part}, {doctor: owed})
    for p in payments:
        key = (p.visit_id, p.currency)
        if p.visit_id not in splits:
            splits[p.visit_id] = work_split(p.visit)
        total, before, owed_before = so_far.get(key, (ZERO, {}, {}))
        total += -p.amount if p.kind == Payment.Kind.REFUND else p.amount
        now = split_amount(total, splits[p.visit_id], p.currency)
        owner, pct = own.get(p.person_id), p.person.referral_pct
        owed_now = {d: rnd(a * pct / 100, p.currency) for d, a in now.items()  # whole lek / cents
                    if pct and owner and owner != d.pk}
        so_far[key] = (total, now, owed_now)
        if start and not start <= p.date <= end:
            continue
        for doctor in set(now) | set(before):
            signed = now.get(doctor, ZERO) - before.get(doctor, ZERO)
            row = rows[doctor.pk]
            row["patients"].add(p.person_id)
            _add(row["received"], p.currency, signed)
            owed = owed_now.get(doctor, ZERO) - owed_before.get(doctor, ZERO)
            if owed:
                _add(debts.setdefault((doctor.pk, owner), {}), p.currency, owed)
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
        still = dict(row["received"])
        for cur, amount in row["paid"].items():
            _add(still, cur, -amount)
        result.append({"doctor": row["doctor"], "patients": len(row["patients"]), "received": _rounded(row["received"]),
                       "paid": _rounded(row["paid"]), "still": _rounded(still),
                       "owes": _rounded(row["owes"]), "owed": _rounded(row["owed"])})
    result.sort(key=lambda r: (r["doctor"].order, r["doctor"].name))
    return {"rows": result, "owing": sorted(owing, key=lambda o: (o["from"].name, o["to"].name, o["currency"]))}


def doctor_work(doctor, start=None, end=None):
    """The treatments this doctor did on finished visits of the period (their own rows, and the rows of their visits
    that name no other doctor), newest first."""
    from django.db.models import Q

    from apps.visits.models import Visit, VisitItem

    items = (VisitItem.objects.filter(Q(doctor=doctor) | Q(doctor__isnull=True, visit__doctor=doctor),
                                      is_extra=False, visit__status=Visit.Status.DONE, visit__archived_at__isnull=True)
             .select_related("visit__person", "visit__doctor").order_by("-visit__date", "-visit_id", "order"))
    return items.filter(visit__date__gte=start, visit__date__lte=end) if start else items


def doctor_statement(doctor, start=None, end=None):
    """One doctor's money for a period (their page after the code, and the monthly statement PDF): what patients paid
    for their work in the period, the balance of all time, what doctors owe each other, their treatments and the
    payments to them."""
    from .models import DoctorPayout

    def mine(money):
        return {"row": next((r for r in money["rows"] if r["doctor"].pk == doctor.pk), None),
                "owing": [o for o in money["owing"] if doctor.pk in (o["from"].pk, o["to"].pk)]}

    return {"doctor": doctor, "period_money": mine(doctors_money(start, end)), "balance": mine(doctors_money()),
            "work": doctor_work(doctor, start, end),
            "payouts": _in(DoctorPayout.objects.filter(to_doctor=doctor).select_related("from_doctor"), start, end),
            "start": start, "end": end}
