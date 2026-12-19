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
from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from .models import ClinicCost, Expense, Payment, to_eur

ZERO = Decimal("0")
PERIODS = [("month", _("This month")), ("last_month", _("Last month")), ("quarter", _("This quarter")),
           ("year", _("This year")), ("all", _("All time"))]
def summary(person):
    """Cost totals per group and currency for one patient:
    [{"group": "travel", "label": "Travel and stay", "totals": {"EUR": Decimal, ...}}, ...] in a fixed order.
    The lead cost from the ad spend is not here: it is shown on Campaigns only (owner, 2026-12-13)."""
    return _by_group(Expense.objects.filter(person=person))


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
    """Paid at this visit, in the currency it is priced in (refunds taken off): payments linked to it (another
    currency only at its frozen, confirmed amount) and credit put on it (F1, apps/finance/ledger.py)."""
    from .ledger import on_visit

    total = sum((on_visit(p, visit) for p in visit.payments.all()), ZERO)
    if visit.pk:
        total += sum((u.applied_amount for u in visit.credit_uses.all()), ZERO)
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
    """The strip on top of the patient's visits: per currency (never mixed) the finished visits' totals, paid and left,
    the planned (not done) ones apart with what was paid on them ahead, and how many visits still wait for their price.
    Visits awaiting pricing never count as money; only done ones are owed (K1a recheck, as ledger.balances)."""
    per, awaiting = {}, 0
    for v in visits:
        m = v.money
        if m["status"] == "awaiting":
            awaiting += 1
        if m["total"] is None:
            continue
        row = per.setdefault(v.amount_currency, {"total": ZERO, "paid": ZERO, "remaining": ZERO, "planned": ZERO,
                                                 "prepaid": ZERO})
        if v.status == v.Status.DONE:
            row["total"] += m["total"]
            row["paid"] += m["paid"]
            row["remaining"] += m["remaining"]
        else:
            row["planned"] += m["total"]
            row["prepaid"] += m["paid"]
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
    return _in(ClinicCost.objects.exclude(status=Expense.Status.CANCELLED), start, end)


def clinic_expenses():
    """L1 review: the patient costs the clinic itself pays. One the patient paid to the supplier directly is not the
    clinic's money: never in Finances' costs, groups, chart, margin or the CSV's sums (the Money tab still lists it)."""
    return Expense.objects.exclude(status=Expense.Status.CANCELLED).filter(paid_by=Expense.PaidBy.CLINIC)


# --- L1: one "+ Cost" ------------------------------------------------------------------------------------------------

def bill_refusal(visit, user):
    """Why this visit's bill may not get a new line now, or None (L1). Prices follow Klinika v2: a confirmed total is
    changed only by an administrator; a free visit or one billed through its preventiv is changed there first."""
    from apps.people.access import is_admin

    if visit.pricing == visit.Pricing.FREE:
        return _("This visit is free. An administrator changes its total first.")
    if visit.quotation_version_id and not visit.has_items:
        return _("This visit is billed through its preventiv: add the line there.")
    if visit.pricing == visit.Pricing.CONFIRMED and not is_admin(user):
        return _("The visit's total is confirmed: only an administrator adds to it.")
    return None


def _saved_once(model, request_key, save):
    """L1: the row already saved with this page's key, else save() in one transaction. Two presses at once: the
    second waits on the key's unique index and returns the first's row; everything it did is undone."""
    if request_key and (same := model.all_objects.filter(request_key=request_key).first()):
        return same
    try:
        with transaction.atomic():
            return save()
    except IntegrityError:
        same = model.all_objects.filter(request_key=request_key).first() if request_key else None
        if same is None:
            raise
        return same


def save_expense(expense, *, user=None, request_key=None, bill_price=None, bill_name=""):
    """Save a patient's cost from "+ Cost" (L1). With bill_price, one line is added to its visit's bill in the same
    transaction: an "other cost" (never a doctor's work), linked to this cost. The cost itself never charges anyone."""
    from apps.visits.models import Visit, VisitItem

    from . import ledger

    def save():
        ledger._lock_person(expense.person)  # two desks saving for one patient go one after the other
        if request_key and (same := Expense.all_objects.filter(request_key=request_key).first()):
            return same
        expense.request_key = request_key
        if bill_price is not None:
            visit = Visit.objects.select_for_update().get(pk=expense.visit_id, person=expense.person)
            if refusal := bill_refusal(visit, user):
                raise ValidationError(refusal)
            expense.billed_item = VisitItem.objects.create(
                visit=visit, name=(bill_name or expense.get_category_display())[:200], quantity=1,
                unit_price=bill_price, is_extra=True, order=100 + visit.items.count())
        expense.save()
        return expense

    saved = _saved_once(Expense, request_key, save)
    if (saved.person_id, saved.visit_id) != (expense.person_id, expense.visit_id):  # nothing was saved by this press
        raise ValidationError(_("This page was already used for another patient or visit. Open it again."))
    return saved


def save_clinic_cost(cost, *, request_key=None):
    def save():
        cost.request_key = request_key
        cost.save()
        return cost

    return _saved_once(ClinicCost, request_key, save) if not cost.pk else save()


def cost_report(start, end):
    """L1: what the clinic's costs did in the period, each currency apart, never mixed: incurred (by the day of the
    work), paid out (by the day the money went out) and still to pay (now, whatever the period), with what is owed to
    each supplier. Costs a patient paid to the supplier directly are not the clinic's and are left out."""
    from django.db.models.functions import Coalesce

    cancelled = Expense.Status.CANCELLED
    rows = [clinic_expenses(), ClinicCost.objects.exclude(status=cancelled)]
    totals, owed = {}, {}

    def add(key, currency, amount):
        totals.setdefault(currency, dict.fromkeys(("incurred", "paid", "outstanding"), ZERO))[key] += amount

    for qs in rows:
        for c in _in(qs, start, end):
            add("incurred", c.currency, c.amount)
        paid = qs.filter(status=Expense.Status.PAID).annotate(paid_day=Coalesce("paid_on", "date"))
        for c in (paid.filter(paid_day__gte=start, paid_day__lte=end) if start else paid):
            add("paid", c.currency, c.amount)
        for c in qs.filter(status=Expense.Status.PLANNED):
            add("outstanding", c.currency, c.amount)
            key = (c.supplier.strip() or str(_("No supplier")), c.currency)
            owed[key] = owed.get(key, ZERO) + c.amount
    return {"totals": dict(sorted(totals.items())),
            "owed": [{"supplier": s, "currency": cur, "amount": a} for (s, cur), a in sorted(owed.items())]}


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
    expenses = _in(clinic_expenses().select_related("person"), start, end)
    clinic_costs = list(clinic_costs_in(start, end))

    from apps.core.models import ClinicSettings

    from . import ledger

    shown_in = ClinicSettings.get().display_currency
    received_by = ledger.received(payments)  # F1c: each currency apart, the same rows as Received, the CSV, the close
    no_rate = [p for p in payments if p.amount_eur is None]  # dollars: no euro value kept, never counted as 0
    received = None if no_rate else sum((p.signed_eur for p in payments), ZERO)
    costs = sum((e.amount_eur or ZERO for e in expenses), ZERO) + sum((c.amount_eur or ZERO for c in clinic_costs), ZERO)

    by_method, by_doctor = {}, {}
    for p in payments:
        if p.amount_eur is None:
            continue  # listed apart (no_rate), never shown as €0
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
    rows, owing, outstanding = [], [], {}
    # Per patient: only people who became patients (leads that never came are not listed one by one).
    for person in Person.objects.filter(pk__in=ids | owing_candidates, patient__isnull=False):
        # F1c: who owes, from the same ledger as the patient file (each currency apart, credit taken off)
        if owes := ledger.owed(person):
            for cur, amount in owes.items():
                outstanding[cur] = outstanding.get(cur, ZERO) + amount
            owing.append({"person": person, "owes": owes, "approx": ledger.approx(owes, shown_in)})
        if person.pk in ids:
            m = money(person)
            paid_period = sum((p.signed_eur for p in payments if p.person_id == person.pk), ZERO)
            costs_period = sum((e.amount_eur or ZERO for e in expenses if e.person_id == person.pk), ZERO)
            rows.append({"person": person, "price": m["price"]["total"], "paid_total": m["paid"], "balance": m["balance"],
                         "credit": m["credit"],
                         "paid": paid_period, "costs": costs_period, "net": paid_period - costs_period})
    rows.sort(key=lambda r: -r["paid"])
    owing.sort(key=lambda r: (r["approx"] is None, -(r["approx"] or ZERO), r["person"].display_name))

    chart_end = end or timezone.localdate()
    months = _months_back(chart_end)
    chart = []
    for first in months:
        last = (first + timedelta(days=32)).replace(day=1) - timedelta(days=1)
        month_payments = Payment.objects.filter(date__gte=first, date__lte=last, status=Payment.Status.PAID)
        chart.append({
            "month": first,
            "received": sum((p.signed_eur for p in month_payments), ZERO),
            "no_rate": ledger.received(p for p in month_payments if p.amount_eur is None),
            "costs": sum((e.amount_eur or ZERO for e in clinic_expenses().filter(date__gte=first, date__lte=last)),
                         ZERO)
                     + sum((c.amount_eur or ZERO for c in clinic_costs_in(first, last)), ZERO),
        })
    top = max([max(c["received"], c["costs"]) for c in chart] + [Decimal("1")])
    for c in chart:
        c["received_pct"] = float(c["received"] * 100 / top)
        c["costs_pct"] = float(c["costs"] * 100 / top)

    return {
        "start": start, "end": end, "shown_in": shown_in,
        "received_by": received_by, "received_approx": ledger.approx(received_by, shown_in),
        "no_rate": ledger.received(no_rate), "outstanding": dict(sorted(outstanding.items())),
        "outstanding_approx": ledger.approx(outstanding, shown_in),
        "received": received, "costs": costs, "net": None if received is None else received - costs,
        "margin": round(float((received - costs) * 100 / received)) if received else None,
        "by_method": _shares(by_method), "by_doctor": _shares(by_doctor),
        "cost_groups": _shares(cost_groups), "rows": rows, "owing": owing, "chart": chart,
        "missing_rate": expenses.filter(amount_eur__isnull=True).count() + sum(c.amount_eur is None for c in clinic_costs),
    }


def _shares(amounts):
    """[(label, amount, % of the total)], biggest first, for the breakdown bars."""
    total = sum(amounts.values(), ZERO)
    return [(label, amount, round(float(amount * 100 / total)) if total > 0 else 0)
            for label, amount in sorted(amounts.items(), key=lambda kv: -kv[1])]


def export_csv(start, end, owner=True):
    """Every payment and cost of the period, one per line, for Excel. Formula-like text is neutralised. Not the Owner
    (ID9 export privilege): Owner-only people are left out."""
    buf = io.StringIO()
    buf.write("﻿")  # so Excel opens accents correctly
    writer = csv.writer(buf, delimiter=";")
    # signed_amount (F1c): in the row's own currency, refunds/reversals/costs minus; value_eur empty when no rate
    writer.writerow(["date", "type", "patient", "detail", "amount", "currency", "value_eur", "signed_amount"])

    def safe(text):
        text = str(text or "")
        return "'" + text if text[:1] in ("=", "+", "-", "@") else text

    payments, expenses = Payment.objects.filter(status=Payment.Status.PAID), Expense.objects.all()
    if not owner:
        payments, expenses = payments.exclude(person__owner_only=True), expenses.exclude(person__owner_only=True)
    for p in _in(payments.select_related("person"), start, end).order_by("date", "id"):
        writer.writerow([p.date.isoformat(), p.get_kind_display(), safe(p.person.display_name), safe(p.get_method_display()),
                         f"{p.amount:.2f}", p.currency, f"{p.signed_eur:.2f}" if p.amount_eur is not None else "",
                         f"{p.signed_amount:.2f}"])
    for e in _in(expenses.exclude(status=Expense.Status.CANCELLED).select_related("person"), start, end).order_by("date", "id"):
        clinic = e.paid_by == Expense.PaidBy.CLINIC  # paid by the patient directly: listed apart, counted 0
        writer.writerow([e.date.isoformat(), str(_("Cost") if clinic else _("Paid by the patient directly")),
                         safe(e.person.display_name), safe(f"{e.get_category_display()} {e.description}".strip()),
                         f"{e.amount:.2f}", e.currency,
                         "" if e.amount_eur is None else f"-{e.amount_eur:.2f}" if clinic else "0.00",
                         f"-{e.amount:.2f}" if clinic else "0.00"])
    for c in clinic_costs_in(start, end).order_by("date", "id"):
        writer.writerow([c.date.isoformat(), str(_("Clinic cost")), "", safe(f"{c.kind} {c.description}".strip()),
                         f"{c.amount:.2f}", c.currency, f"-{c.amount_eur:.2f}" if c.amount_eur is not None else "",
                         f"-{c.amount:.2f}"])
    from apps.marketing.models import AdSpend

    spends = AdSpend.objects.all()
    if start:
        spends = spends.filter(date__gte=start, date__lte=end)
    for s in spends.order_by("date", "campaign_name"):
        writer.writerow([s.date.isoformat(), str(_("Advertising")), "", safe(s.campaign_name), f"{s.spend:.2f}", s.currency,
                         f"-{s.spend_eur:.2f}" if s.spend_eur is not None else "", f"-{s.spend:.2f}"])
    return buf.getvalue()


# ---------- Doctors' money (Finances → Doctors) ----------

CENT = Decimal("0.01")


def _add(totals, currency, amount):
    totals[currency] = totals.get(currency, ZERO) + amount


def split_amount(amount, parts, currency):
    """{doctor: amount} for one payment shared by parts (0..1 each, from work_split): whole lek and euro cents only,
    nothing lost or made up. Each doctor gets their part rounded down; the units left go one by one to the largest
    remainders (ties: the doctor first in the list of doctors). A refund of the same amount gives back the same parts.
    What the parts leave (taxi, hotel… when they add up to less than 1) stays with the clinic."""
    from decimal import ROUND_DOWN, ROUND_HALF_UP

    step = Decimal("1") if currency == "ALL" else CENT
    sign, amount = (-1 if amount < 0 else 1), abs(amount)
    order = sorted(parts, key=lambda d: (getattr(d, "order", 0), getattr(d, "name", ""), getattr(d, "pk", 0)))
    target = (amount * sum(parts.values(), ZERO)).quantize(step, rounding=ROUND_HALF_UP)
    exact = {d: amount * parts[d] for d in order}
    shares = {d: exact[d].quantize(step, rounding=ROUND_DOWN) for d in order}
    left = target - sum(shares.values(), ZERO)
    for d in sorted(order, key=lambda d: exact[d] - shares[d], reverse=True):  # stable: ties keep the doctors' order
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


def applied_events(start=None, end=None):
    """F2a: [(day, person, visit, amount)] of money that paid for visits in the period, in each visit's currency: what a
    paid payment counts on its visit (its frozen applied amount at the confirmed rate, refunds and support's reversals
    minus, on the payment's date; never the part left as credit), and credit put on a visit (on the day it was used;
    the receipt itself was counted once, the day the money came). Older rows without frozen amounts count up to the
    visit's price (ledger.legacy_extra). Cash totals and the payments themselves are unchanged."""
    from .ledger import legacy_extra, on_visit
    from .models import CreditUse

    out, extra = [], {}
    for p in _in(Payment.objects.filter(status=Payment.Status.PAID, visit__isnull=False)
                 .select_related("visit__doctor", "visit__quotation_version", "person")
                 .prefetch_related("visit__items__doctor", "visit__doctor_shares__doctor", "visit__payments",
                                   "visit__credit_uses"), start, end):  # the last two: legacy_extra's visit_money
        amount = on_visit(p)
        if p.applied_amount is None and amount > 0:
            if p.visit_id not in extra:
                extra[p.visit_id] = legacy_extra(p.visit)
            amount -= extra[p.visit_id].get(p.pk, ZERO)
        if amount:
            out.append((p.date, p.person, p.visit, amount))
    uses = CreditUse.objects.select_related("visit__doctor", "visit__quotation_version", "person") \
        .prefetch_related("visit__items__doctor", "visit__doctor_shares__doctor")
    if start:
        uses = uses.filter(created_at__date__gte=start, created_at__date__lte=end)
    out += [(timezone.localdate(u.created_at), u.person, u.visit, u.applied_amount) for u in uses if u.applied_amount]
    return out


def doctor_events(events):
    """A9 (ported from d8a4254): [(day, person, visit, {doctor: amount})] for applied_events, oldest first. Each visit's
    money is split as a running total and each event gets the difference it makes, so instalments and refunds add up
    to the split of the whole (501 + 501 on a 501 treatment + 501 taxi gives the doctor 501, not 251 + 251)."""
    so_far, splits = {}, {}
    for day, person, visit, amount in sorted(events, key=lambda e: e[0]):  # stable within a day
        if visit.pk not in splits:
            splits[visit.pk] = work_split(visit)
        total, before = so_far.get(visit.pk, (ZERO, {}))
        total += amount
        now = split_amount(total, splits[visit.pk], visit.amount_currency)
        so_far[visit.pk] = (total, now)
        yield day, person, visit, {d: now.get(d, ZERO) - before.get(d, ZERO) for d in {*now, *before}}


def doctors_money(start=None, end=None):
    """What each doctor earned, what the clinic paid them, and what one doctor owes another, for the period (all time
    when start is None). Everything stays in its own currency (owner, 2026-12-12, no share %):
    - a doctor earns what patients paid for the treatments that doctor did (F2a: only the part applied to the visit,
      credit when it is used, see applied_events and doctor_events; refunds count negative, payments still expected count nothing; a payment on a visit where two doctors worked is split by the price of each one's
      treatments, see work_split);
    - a doctor who works on another doctor's patient (the patient's own doctor is the doctor of their first visit)
      owes that doctor the % set on the patient (Person.referral_pct) of what the patient paid for that work."""
    from apps.clinic.models import Doctor

    from .models import DoctorPayout

    applied = [(person, visit, parts) for day, person, visit, parts in doctor_events(applied_events())
               if start is None or start <= day <= end]  # A9: the split of everything paid so far, then the period
    own = own_doctors({person.pk for person, _visit, _parts in applied})
    doctors = {d.pk: d for d in Doctor.objects.all()}
    rows = {pk: {"doctor": d, "patients": set(), "received": {}, "paid": {}, "owes": {}, "owed": {}}
            for pk, d in doctors.items()}
    debts = {}  # (from doctor id, to doctor id) -> {currency: amount}
    from apps.quotations.totals import rnd

    for person, visit, parts in applied:
        currency = visit.amount_currency
        for doctor, signed in parts.items():
            row = rows[doctor.pk]
            row["patients"].add(person.pk)
            _add(row["received"], currency, signed)
            owner, pct = own.get(person.pk), person.referral_pct
            if pct and owner and owner != doctor.pk:  # whole lek / cents, like every other amount
                _add(debts.setdefault((doctor.pk, owner), {}), currency, rnd(signed * pct / 100, currency))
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
