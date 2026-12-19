"""F1a: one way to count a patient's money (docs/kartela/F1.md, owner's decisions of 2026-12-13).

- EUR, ALL and USD are never added together. Each currency has its own balance; a clinic may show an approximate
  combined total in the currency it chooses, only when every rate it needs is known (never guessed).
- Money received is counted once, the day it arrives (a Payment). What is not used on a visit is the patient's
  credit, until someone presses "Use credit" (a CreditUse: not a second income).
- A payment in another currency than its visit counts on it only at a rate confirmed at the desk; both amounts and
  the rate are frozen on the payment.
- The same patient, currency and amount within 10 minutes asks "is this a second payment?" first.
- A closed day never changes (finance.models.Payment.save, DayClose); a close and every payment of its day wait for each
  other (a per-day lock), and two desks posting for one patient wait for each other (a lock on the patient's row).
- F1b: a posted payment is never edited. Only support corrects it (`correct`: a linked reversal, optionally a
  replacement, with the reason) or refunds a service already done (`refund_service`: reason, approval, the original,
  capped at what was paid for it, with the approved price reduction so no debt comes back).
Business rules live here, inside transactions; views stay thin (CLAUDE.md rule 6)."""

from collections import defaultdict
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.core import signing
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from .models import CreditUse, DayClose, Payment, drawer_costs, lock_days

ZERO = Decimal("0")
CENT = Decimal("0.01")
DUPLICATE_MINUTES = 10


def rnd(value, currency):
    """Lek in whole lek, euros and dollars in cents."""
    step = Decimal("1") if currency == "ALL" else CENT
    return Decimal(value).quantize(step, rounding=ROUND_HALF_UP)


def _lock_person(person):
    """Two desks (or a desk and support) writing money for one patient go one after the other."""
    from apps.people.models import Person

    list(Person._base_manager.select_for_update().filter(pk=person.pk).values_list("pk", flat=True))


UNCHECKED = object()


def same_request(person, request_key, amount=None, currency=None, method=None, visit=UNCHECKED):
    """The payment already saved with this page's key (a lost answer, a double press), or None. A key is bound to its
    patient: the same key sent for someone else is refused, never answered with another patient's payment. Q1-6: sent
    again with another amount (the back button, a new number typed) is refused too, never answered as if saved.
    Q1 closure: likewise with another method, or for another visit (or none, i.e. credit)."""
    same = Payment.all_objects.filter(request_key=request_key).first() if request_key else None
    if same is not None and same.person_id != person.pk:
        raise ValidationError(_("This page was already used for another patient. Open the payment page again."))
    if same is not None and amount is not None and (same.amount, same.currency) != (rnd(amount, currency), currency):
        raise ValidationError(_("This page was already saved with another amount. Open it again to see what was saved."))
    asked = getattr(visit, "pk", None) or 0
    if visit is UNCHECKED or same is None:
        other_visit = False
    elif same.request_visit is not None:  # what that page asked for: a visit, or 0 for credit
        other_visit = same.request_visit != asked
    else:  # older rows: only where the money landed is known (credit then matches any visit)
        other_visit = same.visit_id not in (None, asked or None)
    if same is not None and ((method is not None and same.method != method) or other_visit):
        raise ValidationError(_("This form was already sent with other details, or it is out of date. Refresh the page "
                                "and try again."))
    return same


SECOND_SALT, SECOND_SECONDS = "finance.second-payment", 30 * 60


def second_token(person, lines):
    """Signed "yes, a second payment" for exactly these lines [(visit pk or None, amount, currency)] of this patient
    (Klinika's pages show it with the look-alike warning)."""
    return signing.dumps({"person": person.pk, "lines": _lines(lines)}, salt=SECOND_SALT)


def second_ok(token, person, lines):
    """True only when the confirmation was given for this patient and these very lines (not changed since)."""
    try:
        data = signing.loads(token or "", salt=SECOND_SALT, max_age=SECOND_SECONDS)
    except signing.BadSignature:
        return False
    return data == {"person": person.pk, "lines": _lines(lines)}


def _lines(lines):
    return sorted([v, str(rnd(a, c)), c] for v, a, c in lines)


def _reversed(payment):
    return any(c.kind == Payment.Kind.REVERSAL and c.status == Payment.Status.PAID for c in payment.corrections.all())


# ---------- what counts where ----------

def on_visit(payment, visit=None):
    """What a paid payment counts on its visit, in the visit's currency (refunds negative). Older rows without frozen
    amounts: the whole amount when the currencies match, else nothing (as before; finance_reconcile lists them)."""
    if payment.visit_id is None or payment.status != Payment.Status.PAID:
        return ZERO
    if payment.applied_amount is not None:
        value = payment.applied_amount
    elif payment.currency == (visit or payment.visit).amount_currency:
        value = payment.amount
    else:
        return ZERO
    return -value if payment.kind in Payment.NEGATIVE else value


def legacy_extra(visit):
    """{payment pk: the part above the visit's priced total} for older rows (before F1, no frozen amounts) that paid
    more than the visit costs, newest money first. That part is the patient's credit; the rows themselves never change."""
    from .services import visit_money

    money = visit_money(visit)
    extra = money["paid"] - money["total"] if money["total"] is not None else ZERO
    out = {}
    if extra <= 0:
        return out
    for p in visit.payments.filter(status=Payment.Status.PAID, applied_amount__isnull=True,
                                   currency=visit.amount_currency, kind__in=(Payment.Kind.PAYMENT, Payment.Kind.DEPOSIT)
                                   ).order_by("-date", "-pk"):
        if extra <= 0:
            break
        out[p.pk] = min(p.amount, extra)
        extra -= out[p.pk]
    return out


def used_from(payment):
    """The part of a received payment that went to its own visit, in the payment's currency."""
    if payment.visit_id is None or payment.kind in Payment.NEGATIVE:
        return ZERO
    if payment.applied_from is not None:
        return payment.applied_from
    if payment.currency != payment.visit.amount_currency:
        return ZERO
    return payment.amount - legacy_extra(payment.visit).get(payment.pk, ZERO)


HELD = (Payment.Status.PAID, Payment.Status.OPENING)  # money the patient has with the clinic: received, or brought


def credit_left(payment):
    """Unused money of one received payment (or of an opening credit), in its currency: not on its visit, not used
    later, not given back, not reversed by support."""
    if payment.status not in HELD or payment.kind in Payment.NEGATIVE or _reversed(payment):
        return ZERO
    used = used_from(payment) + sum((u.amount for u in payment.credit_uses.all()), ZERO)
    returned = sum((r.amount for r in payment.returns.all() if r.status == Payment.Status.PAID and r.visit_id is None),
                   ZERO)  # a refund of the service (visit set) comes out of the visit's part, not the credit
    return max(payment.amount - used - returned, ZERO)


def credit(person):
    """{currency: unused credit} for one patient, each currency apart (older overpayments included, legacy_extra)."""
    out = defaultdict(lambda: ZERO)
    for p in person.payments.filter(status__in=HELD, kind__in=(Payment.Kind.PAYMENT, Payment.Kind.DEPOSIT)) \
            .select_related("visit__quotation_version").prefetch_related("credit_uses", "returns", "corrections"):
        if left := credit_left(p):
            out[p.currency] += left
    return {cur: amount for cur, amount in out.items() if amount}


BALANCE_KEYS = ("total", "paid", "remaining", "credit", "planned", "prepaid")


def balances(person):
    """{currency: {"total", "paid", "remaining", "credit", "planned", "prepaid"}} for one patient. Visits awaiting a
    price count nothing. K1a recheck: only finished (done), priced visits are owed (total/paid/remaining), with or
    without a plan phase; projected and booked ones are shown apart as planned, with what was already paid on them
    (prepaid: allocated to that visit, so not credit and not counted again when the visit is done)."""
    from .services import visit_money

    out = {}
    for visit in person.visits.select_related("quotation_version").prefetch_related("items", "payments", "credit_uses"):
        money = visit_money(visit)
        if money["total"] is None:
            continue
        row = out.setdefault(visit.amount_currency, dict.fromkeys(BALANCE_KEYS, ZERO))
        if visit.status == visit.Status.DONE:
            row["total"] += money["total"]
            row["paid"] += min(money["paid"], money["total"])
            row["remaining"] += money["remaining"]
        else:
            row["planned"] += money["total"]
            row["prepaid"] += min(money["paid"], money["total"])
    for cur, amount in credit(person).items():
        out.setdefault(cur, dict.fromkeys(BALANCE_KEYS, ZERO))["credit"] = amount
    return out


def owing(person_ids):
    """{person id: {currency: still to pay}} for many patients at once, counted as balances() counts "remaining"
    (finished, priced visits only): the Patients list's "Not paid" filter and column (owner, 2026-12-17). Only
    patients who owe something are in it."""
    from apps.visits.models import Visit

    from .services import visit_money

    out = defaultdict(lambda: defaultdict(lambda: ZERO))
    visits = (Visit.objects.filter(person_id__in=person_ids, status=Visit.Status.DONE)
              .exclude(pricing=Visit.Pricing.AWAITING).select_related("quotation_version")
              .prefetch_related("items", "payments", "credit_uses"))
    for visit in visits:
        left = visit_money(visit)["remaining"]
        if left:
            out[visit.person_id][visit.amount_currency] += left
    return {pk: dict(per) for pk, per in out.items()}


def rate(source, target):
    """Units of `target` for 1 unit of `source` from the clinic's rate list, or None when it is not known."""
    if source == target:
        return Decimal("1")
    from apps.core.models import ExchangeRate

    current = ExchangeRate.current()
    if current is None:
        return None
    if (source, target) == ("EUR", "ALL"):
        return current.all_per_eur
    if (source, target) == ("ALL", "EUR"):
        return Decimal("1") / current.all_per_eur
    return None  # dollars: no rate is kept, none is guessed


def approx(amounts, currency):
    """≈ {currency: amount} in one currency, or None when any rate it needs is not known (never guessed, never 0)."""
    total = ZERO
    for cur, amount in amounts.items():
        factor = rate(cur, currency)
        if factor is None:
            return None
        total += amount * factor
    return rnd(total, currency)


def approx_total(rows, currency):
    """≈ what the patient still owes (minus credit) in the clinic's display currency, or None if a rate is missing."""
    return approx({cur: row["remaining"] - row["credit"] for cur, row in rows.items()}, currency)


def received(payments):
    """{currency: signed amount} of paid payments, each currency apart (Finances, Received, the CSV and the day close
    all add up the same rows this way)."""
    out = defaultdict(lambda: ZERO)
    for p in payments:
        if p.status == Payment.Status.PAID:
            out[p.currency] += p.signed_amount
    return dict(sorted(out.items()))


def owed(person):
    """{currency: still to pay minus credit} where that is above 0: what the patient owes, each currency apart."""
    return {cur: row["remaining"] - row["credit"] for cur, row in balances(person).items()
            if row["remaining"] - row["credit"] > 0}


# ---------- before posting: the preview ----------

def duplicates(person, amount, currency, now=None):
    """Payments of the same patient, currency and amount in the last 10 minutes."""
    now = now or timezone.now()
    return list(Payment.objects.filter(person=person, currency=currency, amount=amount,
                                       kind__in=(Payment.Kind.PAYMENT, Payment.Kind.DEPOSIT),
                                       created_at__gte=now - timedelta(minutes=DUPLICATE_MINUTES)))


def preview(person, amount, currency, visit=None, applied_rate=None):
    """What posting would do, without saving: {"to_visit" (visit currency), "from_payment" and "credit" (payment
    currency), "needs_rate", "duplicates"}. A different currency needs a typed rate; nothing is guessed."""
    from .services import visit_money

    amount = rnd(amount, currency)
    if amount <= 0:
        raise ValidationError(_("The amount must be more than 0."))
    result = {"amount": amount, "currency": currency, "visit": visit, "rate": None, "to_visit": ZERO,
              "from_payment": ZERO, "credit": amount, "needs_rate": False,
              "duplicates": duplicates(person, amount, currency)}
    if visit is None:
        return result
    if visit.person_id != person.pk:
        raise ValidationError(_("That visit belongs to another patient."))
    money = visit_money(visit)
    if money["total"] is None:  # awaiting its price, or nothing to pay on it: all of it stays credit
        return result
    target = visit.amount_currency
    if target != currency:
        if applied_rate is None:
            result["needs_rate"] = True
            return result
        applied_rate = Decimal(applied_rate)
        if applied_rate <= 0:
            raise ValidationError(_("The rate must be more than 0."))
        result["rate"] = applied_rate
    factor = result["rate"] or Decimal("1")
    full = rnd(amount * factor, target)
    if full <= money["remaining"]:  # all of it goes to the visit
        to_visit, from_payment = full, amount
    else:  # more than the visit needs (€700 for €600): the rest stays credit, counted once as received today
        to_visit = money["remaining"]
        from_payment = min(rnd(to_visit / factor, currency), amount)
    result.update(to_visit=to_visit, from_payment=from_payment, credit=amount - from_payment)
    return result


class Duplicate(ValidationError):
    """The same patient, currency and amount a few minutes ago: confirm it is a second payment."""


class Changed(ValidationError):
    """What would be posted now is not what the desk reviewed (the visit was paid meanwhile, or a value changed)."""


def summary(plan):
    """The reviewed result of a preview, as plain strings (what Save must still find under the lock)."""
    return {"amount": str(plan["amount"]), "to_visit": str(plan["to_visit"]), "from_payment": str(plan["from_payment"]),
            "credit": str(plan["credit"]), "rate": str(plan["rate"]) if plan["rate"] is not None else None}


@transaction.atomic
def post(person, amount, currency, *, visit=None, applied_rate=None, method=Payment.Method.CASH, date=None,
         request_key=None, confirm_duplicate=False, note="", corrects=None, reason="", expect=None):
    """Save one received payment. The same request_key again returns the first one (a lost answer, a double press);
    a look-alike within 10 minutes needs confirm_duplicate; another currency than the visit needs the typed rate.
    What is not used on the visit stays credit. `expect` (the page's reviewed summary): anything else is refused with
    Changed, checked under the locks. Returns the Payment."""
    _lock_person(person)  # the key and the look-alikes are checked again once the other desk has finished
    if same := same_request(person, request_key, amount, currency, method, visit):
        return same
    if visit is not None:
        from apps.visits.models import Visit

        visit = Visit.objects.select_for_update().get(pk=visit.pk)  # two desks paying one visit: one at a time
    plan = preview(person, amount, currency, visit, applied_rate)
    if plan["needs_rate"]:
        raise ValidationError(_("Type the rate for %(from)s → %(to)s and confirm it.")
                              % {"from": currency, "to": visit.amount_currency})
    if expect is not None and summary(plan) != expect:
        raise Changed(_("Something changed after the check. Look at the new check and save again."))
    if plan["duplicates"] and not confirm_duplicate:
        raise Duplicate(_("The same amount was taken from this patient a few minutes ago. Is this a second payment?"))
    linked = visit is not None and plan["to_visit"] > 0
    payment = Payment(person=person, is_sample=person.is_sample, amount=plan["amount"], currency=currency, method=method,
                      date=date or timezone.localdate(), request_key=request_key or None, note=note[:200],
                      request_visit=(visit.pk if visit is not None else 0) if request_key else None,
                      kind=Payment.Kind.PAYMENT if linked else Payment.Kind.DEPOSIT, visit=visit if linked else None,
                      corrects=corrects, reason=reason[:300])
    if linked:
        payment.applied_amount, payment.applied_from, payment.applied_rate = (
            plan["to_visit"], plan["from_payment"], plan["rate"])
    try:
        with transaction.atomic():
            payment.save()
    except IntegrityError:  # the same request_key saved by a parallel press in the meantime
        same = same_request(person, request_key, amount, currency, method, visit)
        if same is None:
            raise
        return same
    return payment


@transaction.atomic
def settle_expected(payment, *, method=None):
    """"To be paid at the next visit" is now paid: dated today and counted like a payment posted now (on its visit up
    to what it still needs, the rest credit). Another currency than the visit: take it as a new payment with the rate."""
    from apps.visits.models import Visit

    _lock_person(payment.person)
    payment = Payment.objects.select_for_update().get(pk=payment.pk)
    if payment.status != Payment.Status.EXPECTED:
        return payment
    if payment.kind in Payment.NEGATIVE:
        raise ValidationError(_("Only a payment can be marked paid here."))
    visit = Visit.objects.select_for_update().get(pk=payment.visit_id) if payment.visit_id else None
    plan = preview(payment.person, payment.amount, payment.currency, visit)
    if plan["needs_rate"]:
        raise ValidationError(_("The visit is in another currency: take it as a new payment and type the rate."))
    linked = visit is not None and plan["to_visit"] > 0
    payment.status, payment.date = Payment.Status.PAID, timezone.localdate()
    payment.kind = Payment.Kind.PAYMENT if linked else Payment.Kind.DEPOSIT
    payment.visit = visit if linked else None
    if linked:
        payment.applied_amount, payment.applied_from, payment.applied_rate = (
            plan["to_visit"], plan["from_payment"], plan["rate"])
    if method:
        payment.method = method
    payment.save()
    return payment


@transaction.atomic
def use_credit(person, visit, *, user=None, applied_rate=None):
    """Put the patient's credit on a visit, oldest money first, up to what the visit still needs. Credit in another
    currency counts only with a typed rate. Not money received. Returns the CreditUse rows made."""
    from apps.visits.models import Visit

    from .services import visit_money

    _lock_person(person)
    visit = Visit.objects.select_for_update().get(pk=visit.pk, person=person)
    need = visit_money(visit)["remaining"] or ZERO
    target, made = visit.amount_currency, []
    sources = (Payment.objects.select_for_update().filter(
        person=person, status__in=HELD, kind__in=(Payment.Kind.PAYMENT, Payment.Kind.DEPOSIT))
        .order_by("date", "pk"))
    for source in sources:
        if need <= 0:
            break
        left = credit_left(source)
        if not left:
            continue
        if source.currency != target and applied_rate is None:
            continue  # credit in another currency: only with a typed rate
        factor = Decimal(applied_rate) if source.currency != target else Decimal("1")
        full = rnd(left * factor, target)
        applied, taken = (full, left) if full <= need else (need, min(rnd(need / factor, source.currency), left))
        made.append(CreditUse.objects.create(person=person, payment=source, visit=visit, amount=taken,
                                             applied_amount=applied, rate=None if source.currency == target else factor,
                                             created_by=user))
        need -= applied
    return made


@transaction.atomic
def return_credit(source, amount, *, user, method=Payment.Method.CASH, note=""):
    """Give back unused credit (the Owner, or who holds the "refunds" privilege, ID9). A refund linked to the payment
    the credit came from; never more than is left of it. A refund for work already done is not this (refund_service)."""
    from apps.accounts import privileges

    if not privileges.has(user, "refunds"):
        raise ValidationError(_("Giving credit back needs the Owner's permission."))
    _lock_person(source.person)  # the same credit is never given back and used at once
    source = Payment.objects.select_for_update().get(pk=source.pk)
    amount = rnd(amount, source.currency)
    if amount <= 0 or amount > credit_left(source):
        raise ValidationError(_("No more than the unused credit can be given back."))
    if not note.strip():
        raise ValidationError(_("Write the reason the credit is given back."))
    return Payment.objects.create(person=source.person, is_sample=source.is_sample, kind=Payment.Kind.REFUND,
                                  amount=amount, currency=source.currency, method=method, refund_of=source,
                                  note=note.strip()[:200], reason=note.strip()[:300])


# ---------- F1b: support only (manage.py finance_support), never a clinic page ----------

def _support(reason, by):
    if not (reason or "").strip() or not (by or "").strip():
        raise ValidationError(_("Support needs the reason and who approved it."))
    return f"{reason.strip()} · {by.strip()}"[:300]


@transaction.atomic
def correct(original, *, reason, by, amount=None, applied_rate=None, method=None, date=None):
    """Support corrects a posted payment: a reversal linked to it (the same amounts, minus) and, when `amount` is
    given, a replacement posted again the normal way. The original row is never changed. Refused when its credit was
    already used or given back (correct those first).
    F1c: dated on the original's day while no day from it on is closed (that day's close then counts the right cash,
    nothing in "Corrections"); otherwise today, shown under "Corrections" (never back into a closed day)."""
    why = _support(reason, by)
    _lock_person(original.person)
    original = Payment.objects.select_for_update().get(pk=original.pk)
    if date is None:
        date = original.date if not DayClose.objects.filter(day__gte=original.date).exists() else timezone.localdate()
    if original.status != Payment.Status.PAID or original.kind not in (Payment.Kind.PAYMENT, Payment.Kind.DEPOSIT):
        raise ValidationError(_("Only a received payment can be corrected."))
    if _reversed(original):
        raise ValidationError(_("This payment was already corrected."))
    if original.credit_uses.exists() or original.returns.filter(status=Payment.Status.PAID).exists():
        raise ValidationError(_("Its credit was already used or given back: correct that first."))
    reversal = Payment(person=original.person, is_sample=original.is_sample, kind=Payment.Kind.REVERSAL,
                       amount=original.amount, currency=original.currency, method=original.method,
                       date=date or timezone.localdate(), visit=original.visit, applied_amount=original.applied_amount,
                       applied_from=original.applied_from, applied_rate=original.applied_rate, corrects=original,
                       reason=why, note=(_("Correction of %(number)s") % {"number": original.number})[:200],
                       amount_eur=original.amount_eur, rate_used=original.rate_used)
    reversal.keep_frozen_eur = True  # the same euro value as the original, never today's rate
    reversal.save()
    replacement = None
    if amount is not None:
        replacement = post(original.person, amount, original.currency, visit=original.visit,
                           applied_rate=applied_rate or original.applied_rate, method=method or original.method,
                           date=date, confirm_duplicate=True, note=original.note, corrects=original, reason=why)
    return reversal, replacement


@transaction.atomic
def refund_service(original, amount, *, reason, by, method=Payment.Method.CASH, date=None):
    """Support refunds part of a payment for a service already done (exceptional): linked to the original, with the
    reason and who approved it, never more than was paid for that service (earlier refunds of it counted), and the
    visit's price reduced by the same value so no debt comes back."""
    from apps.visits.models import Visit

    why = _support(reason, by)
    _lock_person(original.person)
    original = Payment.objects.select_for_update().get(pk=original.pk)
    if original.status != Payment.Status.PAID or original.kind != Payment.Kind.PAYMENT or original.visit_id is None \
            or _reversed(original):
        raise ValidationError(_("Only a payment made for a visit can be refunded after the service."))
    visit = Visit.objects.select_for_update().get(pk=original.visit_id)
    if not visit.has_items:
        raise ValidationError(_("This visit's price comes from a preventiv: change the preventiv instead."))
    amount = rnd(amount, original.currency)
    earlier = sum((r.amount for r in original.returns.filter(status=Payment.Status.PAID, visit__isnull=False)), ZERO)
    cap = used_from(original) - earlier
    if amount <= 0 or amount > cap:
        raise ValidationError(_("No more than was paid for the service can be refunded (%(cap)s %(currency)s).")
                              % {"cap": cap, "currency": original.currency})
    factor = original.applied_rate or Decimal("1")
    applied = rnd(amount * factor, visit.amount_currency)
    refund = Payment(person=original.person, is_sample=original.is_sample, kind=Payment.Kind.REFUND, amount=amount,
                     currency=original.currency, method=method, date=date or timezone.localdate(), visit=visit,
                     refund_of=original, applied_amount=applied, applied_from=amount, applied_rate=original.applied_rate,
                     reason=why, note=(_("Refund of %(number)s") % {"number": original.number})[:200])
    refund.save()
    visit.discount = (visit.discount or ZERO) + applied  # the approved price reduction: the refund recreates no debt
    visit.save()
    return refund


# ---------- the day close ----------

MOVES = ("cash_in", "cash_out", "expenses", "card", "transfer", "other", "corrections")


def expected(start, moves):
    """Cash that should be in the drawer: opening + cash in − cash out (refunds) − costs paid in cash."""
    return start + moves["cash_in"] - moves["cash_out"] - moves.get("expenses", ZERO)


def day_totals(day, *, since=None):
    """Per currency for one local day: cash in, cash out (refunds), costs paid in cash from the drawer (F1c: only
    those marked so, paid by the clinic, not archived), card, transfer and other, and support's corrections of an
    earlier day (shown apart: no money moved today, the earlier close already counted the cash)."""
    rows = {}
    costs = [cost for qs in drawer_costs() for cost in qs.filter(paid_day__range=(since or day, day))]  # L1: the day it was paid
    for cost in costs:
        rows.setdefault(cost.currency, dict.fromkeys(MOVES, ZERO))["expenses"] += cost.amount
    for p in Payment.objects.filter(date__range=(since or day, day), status=Payment.Status.PAID).select_related("corrects"):
        row = rows.setdefault(p.currency, dict.fromkeys(MOVES, ZERO))
        sign = -1 if p.kind in Payment.NEGATIVE else 1
        if p.corrects_id and p.corrects.date != p.date:
            row["corrections"] += sign * p.amount
        elif p.method == Payment.Method.CASH:
            if p.kind == Payment.Kind.REVERSAL:  # the same day: that cash never came in
                row["cash_in"] -= p.amount
            else:
                row["cash_out" if sign < 0 else "cash_in"] += p.amount
        else:
            key = p.method if p.method in ("card", "transfer") else "other"
            row[key] += sign * p.amount
    return rows


def opening(day):
    """Cash at the start of the day per currency: what was counted at the last close before it."""
    last = DayClose.objects.filter(day__lt=day).order_by("-day").first()
    return {cur: Decimal(v["counted"]) for cur, v in (last.totals if last else {}).items()}


def first_unclosed_cash_day(after, before):
    """The earliest day strictly between two days with cash moved (a cash payment, refund or reversal, or a cost paid
    from the drawer), or None. Days with only card or transfer payments need no close: no cash was skipped."""
    found = [Payment.objects.filter(status=Payment.Status.PAID, method=Payment.Method.CASH, date__gt=after,
                                    date__lt=before).order_by("date").values_list("date", flat=True).first()]
    found += [qs.filter(paid_day__gt=after, paid_day__lt=before).order_by("paid_day")
              .values_list("paid_day", flat=True).first() for qs in drawer_costs()]
    return min((d for d in found if d), default=None)


@transaction.atomic
def close_day(day, counted, *, user, note="", monthly=False):
    """Close one local day: expected cash = opening + cash in − cash out − cash costs, per currency; counted cash and the
    difference kept with the reason (required when they differ). Once only; never changed afterwards.
    F1c: days close in order. Never a future day, never a day before the last close, and never past an open day with
    cash after the last close (its cash would be skipped by the opening). The first close may be any day: what came
    before it is history and needs no close (the safe start; its opening is 0, the float shows as the difference)."""
    lock_days({date.min})  # every close takes this first: two closes go one after the other
    if day > timezone.localdate():
        raise ValidationError(_("A day can be closed only once it has come."))
    if DayClose.objects.filter(day=day).exists():
        raise ValidationError(_("This day is already closed."))
    last = DayClose.objects.order_by("-day").first()
    if last and last.day > day:
        raise ValidationError(_("A later day (%(day)s) is already closed: days are closed in order.")
                              % {"day": f"{last.day:%d.%m.%Y}"})
    start = last.day + timedelta(days=1) if last else day
    if monthly:
        from calendar import monthrange

        if day.day != monthrange(day.year, day.month)[1]:
            raise ValidationError(_("Invalid date."))
        first = day.replace(day=1)
        if last and start < first:
            raise ValidationError(_("Close %(day)s first: it has cash that is not in any close yet.")
                                  % {"day": f"{start:%m.%Y}"})
        start = max(first, start) if last else first
    period_start = start if monthly else None
    # a payment or cash cost being saved on any of these days finishes first; later ones see the close and are refused
    lock_days({start + timedelta(days=n) for n in range((day - start).days + 1)})
    if not monthly and last and (open_day := first_unclosed_cash_day(last.day, day)):
        raise ValidationError(_("Close %(day)s first: it has cash that is not in any close yet.")
                              % {"day": f"{open_day:%d.%m.%Y}"})
    start, moves = opening(day), (day_totals(day, since=period_start) if monthly else day_totals(day))
    totals = {}
    for cur in sorted(set(start) | set(moves) | set(counted)):
        m = moves.get(cur, dict.fromkeys(MOVES, ZERO))
        should = expected(start.get(cur, ZERO), m)
        if cur not in counted:
            raise ValidationError(_("Count the cash in %(currency)s.") % {"currency": cur})
        got = rnd(counted[cur], cur)
        totals[cur] = {"opening": str(start.get(cur, ZERO)), **{k: str(v) for k, v in m.items()},
                       "expected": str(should), "counted": str(got), "difference": str(got - should)}
    if any(Decimal(t["difference"]) for t in totals.values()) and not note.strip():
        raise ValidationError(_("Write the reason for the difference."))
    pay = {}
    if monthly:  # doctors' pay for the calendar month, kept as it is now (agreements.period_pay)
        from .agreements import freeze

        pay = freeze(day.replace(day=1), day)
    try:
        with transaction.atomic():
            return DayClose.objects.create(day=day, period_start=period_start, totals=totals, note=note.strip()[:300],
                                           closed_by=user, doctor_pay=pay)
    except IntegrityError:
        raise ValidationError(_("This day is already closed."))
