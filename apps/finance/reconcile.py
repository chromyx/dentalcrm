"""F1 step 1 (docs/kartela/F1.md §2 and §7): a READ-ONLY look at how today's code counts money, so the owner can
decide V1–V8 on facts. Nothing is saved, changed or sent anywhere.

Two ways of counting exist today: the file's header and Money tab (`services.money`, everything in euros) and each
visit (`services.visit_money`, only payments linked to that visit, in its own currency). This lists, per patient,
the payments that one counts and the other does not, and the money received per currency, month and doctor."""

from collections import defaultdict
from decimal import Decimal

from . import services
from .models import Payment

ZERO = Decimal("0")

# Why a paid payment is counted by the header (euros) but not on any visit (its currency)
DEPOSIT = "deposit_without_visit"  # G1: no visit linked
CURRENCY = "currency_differs_from_visit"  # G2: e.g. EUR paid on a visit priced in ALL
BEFORE_PRICE = "paid_before_price"  # S12: the visit still waits for its price
ON_FREE = "paid_on_free_visit"  # S13
CAUSES = (DEPOSIT, CURRENCY, BEFORE_PRICE, ON_FREE)


def signed(payment):
    return -payment.amount if payment.kind in Payment.NEGATIVE else payment.amount


def not_counted(payment):
    """What of a paid payment no visit counts yet, signed: a received payment less the credit put on visits or given
    back from it (F1); a refund in full. Zero for support's corrections and their originals (they cancel out) and for
    a return of credit (already taken off its source)."""
    if payment.corrects_id or payment.corrections.exists() or payment.refund_of_id:
        return ZERO
    if payment.kind in Payment.NEGATIVE:
        return signed(payment)
    used = sum((u.amount for u in payment.credit_uses.all()), ZERO)
    returned = sum((r.amount for r in payment.returns.filter(status=Payment.Status.PAID, visit__isnull=True)), ZERO)
    return payment.amount - used - returned


def cause(payment):
    """Why this paid payment does not count on its visit, or None when it does."""
    visit = payment.visit
    if visit is None:
        return DEPOSIT
    if payment.applied_amount is not None:  # F1a: posted with frozen amounts, counted on its visit
        return None
    if payment.currency != visit.amount_currency:
        return CURRENCY
    if not visit.is_priced:
        return BEFORE_PRICE
    if visit.pricing == visit.Pricing.FREE:
        return ON_FREE
    return None


def patient(person):
    """One patient: the header's euro figures, the visits per currency, and every payment the visits do not count."""
    payments = [p for p in person.payments.select_related("visit__quotation_version") if p.status == Payment.Status.PAID]
    visits = {}
    for visit in person.visits.select_related("quotation_version").prefetch_related("items", "payments"):
        money = services.visit_money(visit)
        if money["total"] is None:
            continue
        row = visits.setdefault(visit.amount_currency, {"total": ZERO, "paid": ZERO, "remaining": ZERO})
        for key in row:
            row[key] += money[key]
    header = services.money(person)
    outside = [{"payment": p.pk, "cause": c, "currency": p.currency, "amount": amount}
               for p in payments if (c := cause(p)) and (amount := not_counted(p))]
    return {"person": person.pk, "header_eur": {"paid": header["paid"], "balance": header["balance"]},
            "visits": visits, "outside": outside}


def totals():
    """Money received (refunds negative), per (currency, "YYYY-MM", doctor of the visit or "-")."""
    out = defaultdict(lambda: ZERO)
    for p in Payment.objects.filter(status=Payment.Status.PAID).select_related("visit__doctor"):
        doctor = p.visit.doctor.name if p.visit_id and p.visit.doctor_id else "-"
        out[(p.currency, p.date.strftime("%Y-%m"), doctor)] += signed(p)
    return dict(out)


def report():
    """{"checked": patients with payments, "patients": those with a payment the visits do not count,
    "causes": {cause: {currency: amount}}, "totals": totals()}. Read only."""
    from apps.people.models import Person

    checked, flagged = 0, []
    by_cause = {c: defaultdict(lambda: ZERO) for c in CAUSES}
    for person in Person.objects.filter(payments__status=Payment.Status.PAID).distinct().order_by("pk"):
        checked += 1
        row = patient(person)
        if row["outside"]:
            flagged.append(row)
            for item in row["outside"]:
                by_cause[item["cause"]][item["currency"]] += item["amount"]
    return {"checked": checked, "patients": flagged,
            "causes": {c: dict(v) for c, v in by_cause.items() if v}, "totals": totals()}
