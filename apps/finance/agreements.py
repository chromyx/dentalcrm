"""F2b: what doctors would earn under their agreements (Settings → Doctor agreements). A preview only, pending the
owner's decisions in F2_acceptance.md: nothing here writes, pays or settles (no DoctorPayout, no F3), and Finances →
Doctors keeps its own numbers. Off until the Owner turns a pay method on.

Per visit, in its own currency (never mixed):
- each doctor's work = the visit's confirmed total split by work_split (other costs such as taxi or hotel stay out);
- the agreement is the one active on the visit's date (later changes never touch earlier work);
- own patient (the doctor of the patient's first visit, or none) → own %, someone else's → other % (empty = flagged);
- optional lab cost taken off the work first (prorated with the payments);
- pay is released when the visit is fully paid, or with each payment in proportion when the agreement says so:
  the cumulative amount is rounded and what was released before is taken off, so a retried or reapplied payment adds
  nothing and a refund after release takes back its part in the refund's period; "fully paid" is measured against
  the price on each payment's date (a later refund never releases pay in an earlier period);
- a pay method turned off later only stops new agreements: work already done keeps its agreement's terms;
- optional referral: the patient's own doctor gets its % of the work or of the working doctor's pay, paid by that
  doctor or by the clinic;
- fixed monthly amounts once per month of the period."""

from datetime import timedelta
from decimal import Decimal

from django.utils.translation import gettext as _

from apps.quotations.totals import rnd

from .models import DoctorAgreement, Expense, Payment
from .services import ZERO, applied_events, own_doctors, split_amount, visit_money, work_split

COLUMNS = ("own_work", "other_work", "lab", "own_pay", "other_pay", "fixed", "referral_in", "referral_out")


def enabled():
    from apps.core.models import ClinicSettings

    return [m for m in ClinicSettings.get().doctor_pay_methods if m in DoctorAgreement.Method.values]


def agreement_on(agreements, doctor_id, day):
    """The doctor's agreement for work done on `day`: the newest one starting that day or before."""
    return next((a for a in agreements.get(doctor_id, ()) if a.valid_from <= day), None)


def _lab(visit, doctor, workers, currency, flag):
    """The lab costs the clinic pays for this doctor's work on the visit (a lab row with no doctor belongs to the only
    doctor of the visit, else to the visit's doctor). Another currency is flagged, never converted."""
    total = ZERO
    for cost in Expense.objects.filter(visit=visit, category=Expense.Category.LAB, paid_by=Expense.PaidBy.CLINIC
                                       ).exclude(status=Expense.Status.CANCELLED):
        mine = cost.doctor_id == doctor.pk if cost.doctor_id else (
            len(workers) == 1 or visit.doctor_id == doctor.pk)
        if not mine:
            continue
        if cost.currency != currency:
            flag(_("%(patient)s, visit of %(day)s: a lab cost in %(currency)s is not taken off (the visit is in another "
                   "currency).") % {"patient": visit.person, "day": f"{visit.date:%d.%m.%Y}", "currency": cost.currency})
            continue
        total += cost.amount
    return total


def preview(start, end):
    """{"enabled", "rows" (doctor, currency, amounts), "clinic" (per currency: collected, excluded other costs,
    doctors' pay, what the clinic keeps), "held" (pay waiting for a full payment), "flags"} for start..end
    (start None = from the beginning)."""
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

        for doctor, share in work.items():
            ag = agreement_on(agreements, doctor.pk, visit.date)
            if ag is None:  # a method turned off later only stops new agreements: past work keeps its terms
                if in_period:
                    flag(_("%(doctor)s has no agreement in use for %(day)s (%(patient)s): left out.")
                         % {"doctor": doctor, "day": f"{visit.date:%d.%m.%Y}", "patient": person})
                continue
            owner = own.get(person.pk)
            mine = owner in (None, doctor.pk)
            rate = ag.own_rate if mine else ag.other_rate
            if rate is None:
                if in_period:
                    flag(_("%(doctor)s: work on another doctor's patient (%(patient)s) is not agreed, so it earns "
                           "nothing here.") % {"doctor": doctor, "patient": person})
                rate = ZERO
            lab = _lab(visit, doctor, workers, cur, flag) if ag.lab_deduct else ZERO
            entitled = rnd(max(share - lab, ZERO) * rate / 100, cur)
            ref = ag if not mine and ag.referral_pct is not None else None
            paid, done, prev = ZERO, False, dict.fromkeys(("work", "lab", "pay", "ref"), ZERO)
            for day, amount in events:
                paid += amount
                done = paid >= price_on(day)  # a reversal or refund below the price that day takes it back
                released = fraction(paid) if done or ag.release == ag.Release.PROPORTIONAL else ZERO
                now = {"work": rnd(share * fraction(paid), cur), "lab": rnd(lab * released, cur),
                       "pay": rnd(entitled * released, cur)}
                basis = rnd(share * released, cur) if ref and ref.referral_basis == ag.Basis.WORK else now["pay"]
                now["ref"] = rnd(basis * ref.referral_pct / 100, cur) if ref else ZERO
                if inside(day):
                    r = row(doctor.pk, cur)
                    r["own_work" if mine else "other_work"] += now["work"] - prev["work"]
                    r["lab"] += now["lab"] - prev["lab"]
                    r["own_pay" if mine else "other_pay"] += now["pay"] - prev["pay"]
                    money(cur)["doctors"] += now["pay"] - prev["pay"]
                    if ref:
                        row(owner, cur)["referral_in"] += now["ref"] - prev["ref"]
                        if ref.referral_payer == ag.Payer.DOCTOR:
                            r["referral_out"] += now["ref"] - prev["ref"]
                        else:
                            money(cur)["doctors"] += now["ref"] - prev["ref"]
                prev = now
            if entitled and not done and ag.release == ag.Release.FULL:
                out["held"].append({"doctor": doctor, "person": person, "visit": visit, "amount": entitled,
                                    "currency": cur, "left": price_on(end) - max(paid, ZERO)})  # the price at the cutoff

    # shortcut: a month the period touches counts its whole fixed amount once, with the terms on its last day inside
    # the period; prorate part months if the owner asks.
    first = start or min((a.valid_from for ags in agreements.values() for a in ags), default=end)
    month = first.replace(day=1)
    while month <= end:
        following = (month + timedelta(days=32)).replace(day=1)
        last = min(following - timedelta(days=1), end)
        for doctor_id in agreements:
            ag = agreement_on(agreements, doctor_id, last)
            if ag and ag.fixed:
                row(doctor_id, ag.fixed_currency)["fixed"] += ag.fixed
                money(ag.fixed_currency)["doctors"] += ag.fixed
        month = following

    for (doctor_id, cur), r in rows.items():
        r["total"] = r["own_pay"] + r["other_pay"] + r["fixed"] + r["referral_in"] - r["referral_out"]
        out["rows"].append({"doctor": doctors[doctor_id], "currency": cur, **r})
    out["rows"].sort(key=lambda r: (r["doctor"].order, r["doctor"].name, r["currency"]))
    out["clinic"] = [{"currency": cur, **m, "keeps": m["collected"] - m["doctors"]} for cur, m in sorted(clinic.items())]
    out["held"].sort(key=lambda h: (h["doctor"].name, h["visit"].date))
    return out
