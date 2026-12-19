"""F2b, owner's rules of 2026-12-16: a doctor gets the value of their own work minus the costs of that work (WORK),
or an agreed wage (SALARY). Never a percentage: older percentage agreements stay stored, are never counted and are
listed to review. Off until the Owner turns a pay method on (Settings → Doctor agreements); the pay shows on
Finances → Doctors. Nothing here pays or settles: payments to doctors stay DoctorPayout rows typed by hand.

Per visit, in its own currency (never mixed):
- each doctor's work = the visit's confirmed total split by work_split (other costs such as taxi or hotel stay out);
- the agreement is the one active on the visit's date (later changes never touch earlier work);
- WORK: the costs of that work are taken off first (see _costs: the clinic's clinical costs recorded on the visit,
  for the doctor they name, or the visit's only doctor). A cost the records do not tie to one doctor, or kept in
  another currency, is listed to review and taken off from nobody;
- pay is released when the visit is fully paid, or with each payment in proportion when the agreement says so:
  the cumulative amount is rounded and what was released before is taken off, so a retried or reapplied payment adds
  nothing and a refund after release takes back its part in the refund's period; "fully paid" is measured against
  the price on each payment's date (a later refund never releases pay in an earlier period);
- a pay method turned off later only stops new agreements: work already done keeps its agreement's terms;
- SALARY: the wage once per month of the period; their work earns nothing more.
A closed month keeps the pay frozen at its close (freeze, period_pay); a later change shows as a difference to review."""

from datetime import date, timedelta
from decimal import Decimal

from django.utils.translation import gettext as _

from apps.quotations.totals import rnd

from .models import DayClose, DoctorAgreement, Expense, Payment
from .services import ZERO, applied_events, own_doctors, split_amount, visit_money, work_split

COLUMNS = ("own_work", "other_work", "lab", "own_pay", "other_pay", "fixed")
APPROVED = (DoctorAgreement.Method.WORK, DoctorAgreement.Method.SALARY)
# the clinic's clinical costs on a visit; travel, food and advertising are never a doctor's work
COST_CATEGORIES = [c for c, g in Expense.GROUP_OF.items() if g == Expense.Group.CLINIC]


def enabled():
    from apps.core.models import ClinicSettings

    return [m for m in ClinicSettings.get().doctor_pay_methods if m in APPROVED]


def agreement_on(agreements, doctor_id, day):
    """The doctor's agreement for work done on `day`: the newest one starting that day or before."""
    return next((a for a in agreements.get(doctor_id, ()) if a.valid_from <= day), None)


def _costs(visit, workers, flag):
    """{doctor: the costs of their work on this visit, in the visit's currency}. A cost counts when the clinic pays it
    (not cancelled, not put on the patient's bill) and its category is clinical. It belongs to the doctor it names, or
    to the visit's only doctor; with several doctors and none named, a doctor who did no work on the visit, or another
    currency, it is flagged and taken off from nobody (never guessed, never converted)."""
    out = {}
    for cost in Expense.objects.filter(visit=visit, category__in=COST_CATEGORIES, paid_by=Expense.PaidBy.CLINIC,
                                       billed_item__isnull=True).exclude(status=Expense.Status.CANCELLED):
        where = {"patient": visit.person, "day": f"{visit.date:%d.%m.%Y}", "amount": cost.amount,
                 "currency": cost.currency, "what": cost.get_category_display()}
        doctor = cost.doctor if cost.doctor_id else (next(iter(workers)) if len(workers) == 1 else None)
        if doctor is None:
            flag(_("%(patient)s, visit of %(day)s: %(what)s %(amount)s %(currency)s names no doctor and several doctors "
                   "worked. Taken off from nobody: set the doctor on the cost.") % where)
        elif doctor not in workers:
            flag(_("%(patient)s, visit of %(day)s: %(what)s %(amount)s %(currency)s names %(doctor)s, who has no work on "
                   "this visit. Taken off from nobody.") % (where | {"doctor": doctor}))
        elif cost.currency != visit.amount_currency:
            flag(_("%(patient)s, visit of %(day)s: %(what)s %(amount)s %(currency)s is in another currency than the "
                   "visit. Taken off from nobody (never converted).") % where)
        else:
            out[doctor] = out.get(doctor, ZERO) + cost.amount
    return out


def _unlinked(start, end, flag):
    """Clinical costs the clinic paid for a patient with no visit: no work to take them off from."""
    costs = Expense.objects.filter(visit__isnull=True, category__in=COST_CATEGORIES, paid_by=Expense.PaidBy.CLINIC,
                                   billed_item__isnull=True, date__lte=end).exclude(status=Expense.Status.CANCELLED)
    for cost in (costs.filter(date__gte=start) if start else costs).select_related("person"):
        flag(_("%(patient)s, %(day)s: %(what)s %(amount)s %(currency)s is on no visit, so it is taken off from nobody. "
               "Put it on the visit it belongs to.") % {"patient": cost.person, "day": f"{cost.date:%d.%m.%Y}",
                                                         "what": cost.get_category_display(), "amount": cost.amount,
                                                         "currency": cost.currency})


def preview(start, end):
    """{"enabled", "rows" (doctor, currency, amounts), "clinic" (per currency: collected, excluded other costs,
    doctors' pay, what the clinic keeps), "held" (pay waiting for a full payment), "flags"} for start..end
    (start None = from the beginning), from the records as they are now."""
    from apps.clinic.models import Doctor

    methods = enabled()
    out = {"enabled": methods, "rows": [], "clinic": [], "held": [], "flags": []}
    if not methods:
        return out
    agreements = {}
    for a in DoctorAgreement.objects.select_related("doctor").order_by("-valid_from", "-pk"):
        agreements.setdefault(a.doctor_id, []).append(a)
    doctors = {d.pk: d for d in Doctor.objects.all()}
    rows, clinic, flags = {}, {}, out["flags"]

    def row(doctor_id, currency):
        return rows.setdefault((doctor_id, currency), dict.fromkeys(COLUMNS, ZERO))

    def money(currency):
        return clinic.setdefault(currency, {"collected": ZERO, "extras": ZERO, "doctors": ZERO})

    def flag(text):
        if text not in flags:
            flags.append(text)

    def inside(day):
        return (start is None or start <= day) and day <= end

    def legacy(ag):
        flag(_("%(doctor)s: the agreement from %(day)s is a percentage (%(method)s), which the clinic no longer uses. "
               "It is not counted: add a new agreement (own work minus its costs, or a wage).")
             % {"doctor": ag.doctor, "day": f"{ag.valid_from:%d.%m.%Y}", "method": ag.get_method_display()})

    by_visit = {}
    for day, person, visit, amount in sorted(applied_events(), key=lambda e: e[0]):  # stable: same day keeps its order
        if day <= end:
            by_visit.setdefault(visit.pk, (person, visit, []))[2].append((day, amount))
    own = own_doctors({person.pk for person, _v, _e in by_visit.values()})

    for person, visit, events in by_visit.values():
        cur = visit.amount_currency
        money(cur)["collected"] += sum((a for d, a in events if inside(d)), ZERO)
        total = visit_money(visit)["total"] or ZERO
        # an approved service refund lowers the visit's price (ledger.refund_service): measure against the price
        # before it, so earlier periods keep what they released and the refund takes back only its own part
        refunds = [(p.date, p.applied_amount or ZERO) for p in visit.payments.all() if p.refund_of_id
                   and p.kind == Payment.Kind.REFUND and p.status == Payment.Status.PAID]
        base = total + sum((a for _d, a in refunds), ZERO)
        if base <= 0:  # a free visit; a fully refunded one still keeps what earlier periods released
            continue

        def price_on(day):
            """The visit's price on `day`: refunds lower it only from their own date (never retroactively)."""
            return base - sum((a for d, a in refunds if d <= day), ZERO)

        in_period = any(inside(d) for d, _a in events)
        items = [i for i in visit.items.all() if not i.is_extra]
        workers = {i.done_by for i in items if i.done_by is not None}
        if visit.agreed_total is not None and len(workers) > 1 and not visit.doctor_shares.all():
            if in_period:
                flag(_("%(patient)s, visit of %(day)s: several doctors and no share for each. Nothing is guessed; "
                       "set the shares first.") % {"patient": person, "day": f"{visit.date:%d.%m.%Y}"})
            continue
        work = split_amount(base, work_split(visit), cur)
        extras = base - sum(work.values(), ZERO)

        def fraction(paid):
            return min(max(paid, ZERO), base) / base

        paid = before = ZERO
        for day, amount in events:  # other costs (taxi, hotel…) collected: never anyone's work
            paid += amount
            now = rnd(extras * fraction(paid), cur)
            if inside(day):
                money(cur)["extras"] += now - before
            before = now

        costs = None
        for doctor, share in work.items():
            ag = agreement_on(agreements, doctor.pk, visit.date)
            if ag is None or ag.method not in APPROVED:  # a method turned off later keeps past work's terms
                if in_period and ag:
                    legacy(ag)
                elif in_period:
                    flag(_("%(doctor)s has no agreement in use for %(day)s (%(patient)s): left out.")
                         % {"doctor": doctor, "day": f"{visit.date:%d.%m.%Y}", "patient": person})
                continue
            mine = own.get(person.pk) in (None, doctor.pk)
            rate = ag.own_rate if mine else ag.other_rate
            lab = ZERO
            if ag.method == ag.Method.WORK:
                if costs is None:
                    costs = _costs(visit, set(work) | workers, flag if in_period else (lambda text: None))
                lab = costs.get(doctor, ZERO)
                if lab > share and in_period:
                    flag(_("%(patient)s, visit of %(day)s: the costs of %(doctor)s's work are more than the work. "
                           "Their pay for it is 0; the rest stays with the clinic.")
                         % {"patient": person, "day": f"{visit.date:%d.%m.%Y}", "doctor": doctor})
            entitled = rnd(max(share - lab, ZERO) * rate / 100, cur)
            paid, done, prev = ZERO, False, dict.fromkeys(("work", "lab", "pay"), ZERO)
            for day, amount in events:
                paid += amount
                done = paid >= price_on(day)  # a reversal or refund below the price that day takes it back
                released = fraction(paid) if done or ag.release == ag.Release.PROPORTIONAL else ZERO
                # owner, 2026-12-19: a refund never shrinks the costs. They come off in step with what is paid of
                # the price that day (a refund lowers that price), the work with what is paid of the full price.
                price = price_on(day)
                share_of_price = min(max(paid, ZERO) / price, 1) if price > 0 else 1
                lab_part = (1 if done else share_of_price) if released else ZERO
                now = {"work": rnd(share * fraction(paid), cur), "lab": rnd(min(lab, share) * lab_part, cur),
                       "pay": rnd(max(share * released - lab * lab_part, ZERO) * rate / 100, cur)}
                if inside(day):
                    r = row(doctor.pk, cur)
                    r["own_work" if mine else "other_work"] += now["work"] - prev["work"]
                    r["lab"] += now["lab"] - prev["lab"]
                    r["own_pay" if mine else "other_pay"] += now["pay"] - prev["pay"]
                    money(cur)["doctors"] += now["pay"] - prev["pay"]
                prev = now
            if entitled and not done and ag.release == ag.Release.FULL:
                out["held"].append({"doctor": doctor, "person": person, "visit": visit, "amount": entitled,
                                    "currency": cur, "left": price_on(end) - max(paid, ZERO)})  # the price at the cutoff

    _unlinked(start, end, flag)
    # shortcut: a month the period touches counts its whole wage once, with the terms on its last day inside the
    # period; prorate part months if the owner asks.
    first = start or min((a.valid_from for ags in agreements.values() for a in ags), default=end)
    month = first.replace(day=1)
    while month <= end:
        following = (month + timedelta(days=32)).replace(day=1)
        last = min(following - timedelta(days=1), end)
        for doctor_id in agreements:
            ag = agreement_on(agreements, doctor_id, last)
            if ag and ag.method not in APPROVED:
                legacy(ag)
            elif ag and ag.fixed:
                row(doctor_id, ag.fixed_currency)["fixed"] += ag.fixed
                money(ag.fixed_currency)["doctors"] += ag.fixed
        month = following

    for (doctor_id, cur), r in rows.items():
        r["total"] = r["own_pay"] + r["other_pay"] + r["fixed"]
        out["rows"].append({"doctor": doctors[doctor_id], "currency": cur, **r})
    out["rows"].sort(key=lambda r: (r["doctor"].order, r["doctor"].name, r["currency"]))
    out["clinic"] = [{"currency": cur, **m, "keeps": m["collected"] - m["doctors"]} for cur, m in sorted(clinic.items())]
    out["held"].sort(key=lambda h: (h["doctor"].name, h["visit"].date))
    return out


def _closed():
    """([{"close", "first", "kept" {(doctor pk, currency): stored row}, "now" (preview of that month as it is now)}],
    carry {(doctor pk, currency): amount}) over every month close with pay kept. carry = what the records now give the
    closed months minus what they kept: it goes into the first open month, so closed + open = the records, while
    every closed month keeps its own pay. Month closes follow each other (ledger.close_day), so that month is the one
    after the last close."""
    months, carry = [], {}
    # shortcut: one full preview per closed month on each call; fine for a clinic's years, cache if it gets slow
    for close in DayClose.objects.exclude(doctor_pay={}).order_by("day"):
        first = date.fromisoformat(close.doctor_pay["from"])
        kept = {(r["doctor"], r["currency"]): r for r in close.doctor_pay["rows"]}
        now = preview(first, close.day)
        again = {(r["doctor"].pk, r["currency"]): r["total"] for r in now["rows"]}
        for key in set(kept) | set(again):
            carry[key] = carry.get(key, ZERO) + again.get(key, ZERO) - Decimal(kept[key]["total"] if key in kept else 0)
        months.append({"close": close, "first": first, "kept": kept, "again": again, "now": now})
    return months, {k: v for k, v in carry.items() if v}


def freeze(first, last):
    """A calendar month's pay as its month close keeps it (DayClose.doctor_pay), amounts as text, with what changed in
    earlier closed months since their close ("carried"). {} while off."""
    r = preview(first, last)
    if not r["enabled"]:
        return {}
    rows = {(x["doctor"].pk, x["currency"]): {k: x[k] for k in (*COLUMNS, "total")} for x in r["rows"]}
    for key, amount in _closed()[1].items():
        row = rows.setdefault(key, dict.fromkeys((*COLUMNS, "total"), ZERO))
        row["carried"], row["total"] = amount, row["total"] + amount
    return {"from": first.isoformat(), "rows": [{"doctor": pk, "currency": cur, **{k: str(v) for k, v in r.items()}}
                                                for (pk, cur), r in sorted(rows.items(), key=str)]}


def period_pay(start, end):
    """Finances → Doctors: {"enabled", "rows" (doctor, currency, work, COLUMNS, carried, total, paid by the clinic),
    "held", "flags", "frozen" (closed months inside)} for start..end. A closed month wholly inside the period counts as
    kept at its close; what changed in closed months since is added to the first open month and listed to review."""
    from apps.clinic.models import Doctor

    from .models import DoctorPayout

    out = {"enabled": enabled(), "rows": [], "held": [], "flags": [], "frozen": []}
    if not out["enabled"]:
        return out
    names = {d.pk: d for d in Doctor.objects.all()}
    totals = {}

    def add(doctor_pk, cur, values):
        t = totals.setdefault((doctor_pk, cur), dict.fromkeys((*COLUMNS, "carried", "total", "paid"), ZERO))
        for k, v in values.items():
            t[k] += Decimal(v)

    def flag(text):
        if text not in out["flags"]:
            out["flags"].append(text)

    def take(result):
        for r in result["rows"]:
            add(r["doctor"].pk, r["currency"], {k: r[k] for k in (*COLUMNS, "total")})
        for f in result["flags"]:
            flag(f)
        return result

    months, carry = _closed()
    cursor = start
    for m in months:
        close, first = m["close"], m["first"]
        if (start is not None and first < start) or close.day > end:  # not wholly inside: read as it is now
            continue
        if cursor is None or cursor < first:
            take(preview(cursor, first - timedelta(days=1)))
        for (pk, cur), r in m["kept"].items():
            add(pk, cur, {k: v for k, v in r.items() if k not in ("doctor", "currency")})
            m["again"].setdefault((pk, cur), ZERO)
        for (pk, cur), now in m["again"].items():
            kept = m["kept"].get((pk, cur), {})
            if diff := now - Decimal(kept.get("total", 0)) + Decimal(kept.get("carried", 0)):
                flag(_("%(month)s is closed and keeps its pay. Since the close, the records give %(doctor)s %(diff)s "
                       "%(currency)s more for it (a minus is less): a cost, visit or agreement changed. It is added "
                       "to the first open month; check it.") % {"month": f"{first:%m.%Y}", "doctor": names[pk],
                                                                 "diff": diff, "currency": cur})
        for f in m["now"]["flags"]:
            flag(f)
        out["frozen"].append({"from": first, "to": close.day, "closed_at": close.closed_at})
        cursor = close.day + timedelta(days=1)
    if cursor is None or cursor <= end:
        out["held"] = take(preview(cursor, end))["held"]
    opens = months[-1]["close"].day + timedelta(days=1) if months else None
    if opens and (start is None or start <= opens) and opens <= end:
        for (pk, cur), amount in carry.items():
            add(pk, cur, {"carried": amount, "total": amount})
    paid = DoctorPayout.objects.filter(from_doctor__isnull=True, date__lte=end)
    for p in paid.filter(date__gte=start) if start else paid:  # the clinic's payments; between doctors is F3
        add(p.to_doctor_id, p.currency, {"paid": p.amount})
    out["rows"] = sorted(({"doctor": names[pk], "currency": cur, "work": t["own_work"] + t["other_work"], **t}
                          for (pk, cur), t in totals.items()),
                         key=lambda r: (r["doctor"].order, r["doctor"].name, r["currency"]))
    return out
