"""F3a: what is owed, read only (F3a_acceptance.md). Nothing here writes, pays, offsets or settles: it reconciles the
records that already exist (applied payments, Person.referral_pct, valid DoctorPayout rows) for the Owner.

Three parties, never mixed:
- patients: what finished, priced visits still expect (visits_summary; an expectation, never revenue);
- the clinic and each doctor: the doctor's gross production (what patients paid for their work) and the clinic's
  payments to them. No confirmed pay rule exists yet (F2b agreements stay a simulation), so production is shown as
  information and never turned into the clinic's debt;
- doctor to doctor: one line per direction and currency, opening + movements − settlements = closing. A movement is
  the patient's own doctor's % of what the patient paid for another doctor's work, on the payment's date (refunds
  and reversals negative, on theirs); a settlement is a DoctorPayout from that doctor to that doctor in that
  currency. Both directions stay gross: the net is information, nothing is offset.

Attribution as Finances → Doctors reads it today: the patient's own doctor is the doctor of their first visit
(services.own_doctors) and the % is the patient's current one. Both can still be edited, so a past period can change;
patients where that reading is ambiguous are listed to review (see DOREZIMI F3a for freezing it before a migration)."""

from decimal import Decimal, InvalidOperation

from django.core import signing
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.quotations.totals import rnd

from .models import DoctorPaymentReport, DoctorPayout
from .services import ZERO, applied_events, doctor_events, own_doctors, visit_money, visits_summary


def _owners_to_review(person_ids):
    """Patients whose own doctor is not clear: several doctors on the first day, or a first visit with no doctor."""
    from apps.visits.models import Visit

    first = {}
    for person_id, day, doctor_id in (Visit.objects.filter(person_id__in=person_ids)
                                      .order_by("person_id", "date", "pk").values_list("person_id", "date", "doctor_id")):
        f = first.setdefault(person_id, {"day": day, "doctors": set()})
        if day == f["day"]:
            f["doctors"].add(doctor_id)
    return [pk for pk, f in first.items() if len(f["doctors"]) > 1]


def reconcile(start, end):
    """{"patients" (per currency), "clinic" (per doctor and currency), "lines" (doctor to doctor, per direction and
    currency), "nets" (information only), "review"} for start..end (start None = from the beginning)."""
    from apps.clinic.models import Doctor
    from apps.people.models import Person
    from apps.visits.models import Visit

    def inside(day):
        return start is None or day >= start

    review = []

    def flag(text):
        if text not in review:
            review.append(text)

    events = [e for e in doctor_events(applied_events()) if e[0] <= end]  # A9: running split, oldest first
    own = own_doctors({person.pk for _d, person, _v, _a in events})
    lines, clinic = {}, {}

    def line(src, dst, cur):
        return lines.setdefault((src, dst, cur), {"opening": ZERO, "moves": ZERO, "settled": ZERO, "accrued": ZERO,
                                                  "paid_all": ZERO, "events": 0, "sources": [], "settlements": []})

    for day, person, visit, parts in events:
        cur, owner, pct = visit.amount_currency, own.get(person.pk), person.referral_pct
        for doctor, signed in parts.items():
            c = clinic.setdefault((doctor.pk, cur), {"production": ZERO, "production_all": ZERO, "paid": ZERO,
                                                     "paid_all": ZERO})
            c["production_all"] += signed
            if inside(day):
                c["production"] += signed
            if not pct or owner in (None, doctor.pk):
                if pct and owner is None:
                    flag(_("%(patient)s has a %% for their own doctor but no visit with a doctor: nothing is owed.")
                         % {"patient": person})
                continue
            share = rnd(signed * pct / 100, cur)  # the same rounding as Finances → Doctors
            if not share:
                continue
            ln = line(doctor.pk, owner, cur)
            ln["accrued"] += share
            ln["events"] += 1
            if inside(day):
                ln["moves"] += share
                ln["sources"].append({"day": day, "person": person, "visit": visit, "paid": signed, "pct": pct,
                                      "amount": share})
            else:
                ln["opening"] += share

    for p in DoctorPayout.objects.filter(date__lte=end).select_related("from_doctor", "to_doctor"):  # valid: not archived
        if p.from_doctor_id is None:  # the clinic paid: never settles what doctors owe each other
            c = clinic.setdefault((p.to_doctor_id, p.currency), {"production": ZERO, "production_all": ZERO,
                                                                 "paid": ZERO, "paid_all": ZERO})
            c["paid_all"] += p.amount
            if inside(p.date):
                c["paid"] += p.amount
            continue
        ln = line(p.from_doctor_id, p.to_doctor_id, p.currency)  # only its own direction and currency
        ln["paid_all"] += p.amount  # real settlements through the end, apart from the opening (which can be an accrual)
        if inside(p.date):
            ln["settled"] += p.amount
            ln["settlements"].append(p)
        else:
            ln["opening"] -= p.amount

    doctors = {d.pk: d for d in Doctor.objects.all()}
    out_lines = []
    for (src, dst, cur), ln in lines.items():
        closing = ln["opening"] + ln["moves"] - ln["settled"]
        out_lines.append({"from": doctors[src], "to": doctors[dst], "currency": cur, "opening": ln["opening"],
                          "moves": ln["moves"], "settled": ln["settled"], "closing": closing,
                          # a payout where nothing was ever owed that way; a refund after a payout is an excess
                          "unmatched": bool(ln["paid_all"]) and not ln["events"],
                          "excess": closing < 0, "sources": ln["sources"], "settlements": ln["settlements"]})
    out_lines.sort(key=lambda r: (r["from"].name, r["to"].name, r["currency"]))
    for r in out_lines:
        if r["unmatched"]:
            flag(_("%(from)s paid %(to)s in %(currency)s, but nothing is owed that way in that currency.")
                 % {"from": r["from"], "to": r["to"], "currency": r["currency"]})
        elif r["excess"]:
            flag(_("%(from)s paid %(to)s more than is owed in %(currency)s.")
                 % {"from": r["from"], "to": r["to"], "currency": r["currency"]})

    nets = []
    for r in out_lines:
        back = next((b for b in out_lines if (b["from"], b["to"], b["currency"]) == (r["to"], r["from"], r["currency"])),
                    None)
        if back and r["from"].pk < r["to"].pk:  # each pair once
            nets.append({"a": r["from"], "b": r["to"], "currency": r["currency"], "a_to_b": r["closing"],
                         "b_to_a": back["closing"], "net": r["closing"] - back["closing"]})

    unclear = _owners_to_review({person.pk for _d, person, _v, _a in events})
    people = Person.objects.in_bulk(unclear)
    for pk in unclear:
        flag(_("%(patient)s: several doctors on the first visit day, so their own doctor is not clear. Check it "
               "before any %% between doctors is confirmed.") % {"patient": people[pk]})

    out_clinic = [{"doctor": doctors[pk], "currency": cur, **c} for (pk, cur), c in clinic.items()
                  if any(c.values())]
    out_clinic.sort(key=lambda r: (r["doctor"].order, r["doctor"].name, r["currency"]))
    from .agreements import enabled

    if out_clinic and not enabled():  # with a pay method on, the pay is on Finances → Doctors
        flag(_("No pay rule is confirmed yet: a doctor's production is not the clinic's debt. Doctor agreements "
               "stay a preview until the owner confirms them."))

    visits = list(Visit.objects.filter(status=Visit.Status.DONE).select_related("quotation_version")
                  .prefetch_related("items", "payments", "credit_uses"))  # visit_money reads only these
    for v in visits:
        v.money = visit_money(v)
    patients = visits_summary(visits)  # as of today: what finished visits still expect
    return {"patients": patients, "clinic": out_clinic, "lines": out_lines, "nets": nets, "review": review,
            "unclear": set(unclear)}


# ---------- F3b: a doctor reports paying another doctor; the receiver or the Owner confirms it once ----------
# Identity: the doctor whose code is open on this login (views._unlocked_doctor), checked on every request, or the
# Owner. Pending reports change no balance. A confirmation locks both doctors (so reports and confirmations of a pair
# run one at a time), recomputes the line as of today and refuses when its terms changed or the amount is above it.

Report = DoctorPaymentReport
PENDING = Report.Status.PENDING


def _terms(line):
    """The line's sources as kept on a report: day, patient, visit, the paid basis, the %, the amount."""
    return [[s["day"].isoformat(), s["person"].pk, s["visit"].pk, str(s["paid"]), str(s["pct"]), str(s["amount"])]
            for s in line["sources"]] if line else []


def _line(src, dst, cur):
    """(the line from src to dst in cur as of today or None, unclear: bool)."""
    r = reconcile(None, timezone.localdate())
    line = next((x for x in r["lines"] if (x["from"].pk, x["to"].pk, x["currency"]) == (src, dst, cur)), None)
    return line, bool(line) and any(s["person"].pk in r["unclear"] for s in line["sources"])


def _pending(src, dst, cur, exclude=None):
    reports = Report.objects.filter(from_doctor_id=src, to_doctor_id=dst, currency=cur, status=PENDING)
    return sum((r.amount for r in reports.exclude(pk=exclude)), ZERO)


def _lock_pair(a, b):
    from apps.clinic.models import Doctor

    list(Doctor.objects.select_for_update(no_key=True).filter(pk__in=(a, b)).order_by("pk"))  # rows that point at
    # a doctor (a payment, a visit line) can still be written meanwhile; F3 decisions on the pair go one at a time


def _lock_people(pks):
    """The patients behind a line, by pk: the row lock ledger.post / correct / refund_service take first, so a payment,
    correction or refund for them waits until this confirmation ends, or this one sees it. Order everywhere: the two
    doctors, then patients by pk; the ledger never locks a doctor and holds one patient at a time, so no cycle."""
    from apps.people.models import Person

    from apps.visits.models import Visit

    list(Person._base_manager.select_for_update().filter(pk__in=pks).order_by("pk").values_list("pk", flat=True))
    # then their visits: the first visit's doctor is the patient's own doctor and each visit's doctor gets the work.
    # NO KEY UPDATE: a visit edit or move waits (save_visit also locks the patient first), a payment on it does not.
    list(Visit._base_manager.select_for_update(no_key=True).filter(person_id__in=pks).order_by("pk")
         .values_list("pk", flat=True))


def _locked_line(src, dst, cur):
    """_line read again under the locks of every patient behind it and their visits, until no new patient shows up."""
    locked = set()
    while True:
        line, unclear = _line(src, dst, cur)
        people = {s["person"].pk for s in line["sources"]} if line else set()
        if people <= locked:
            return line, unclear
        _lock_people(people - locked)
        locked |= people


def doctor_lines(doctor):
    """What this doctor owes other doctors and what they owe them, per doctor and currency, with what is pending:
    [{"out", "other", "currency", "due", "pending", "open", "reports", "unclear"}]. Only doctor names and amounts:
    no patient, no source."""
    r = reconcile(None, timezone.localdate())
    rows = {}
    for x in r["lines"]:
        if doctor in (x["from"], x["to"]) and x["closing"]:
            rows[(x["from"].pk, x["to"].pk, x["currency"])] = {
                "out": x["from"] == doctor, "other": x["to"] if x["from"] == doctor else x["from"],
                "currency": x["currency"], "due": x["closing"], "reports": [],
                "unclear": any(s["person"].pk in r["unclear"] for s in x["sources"])}
    for rep in (Report.objects.filter(status=PENDING).filter(from_doctor=doctor) | Report.objects.filter(
            status=PENDING, to_doctor=doctor)).select_related("from_doctor", "to_doctor").order_by("reported_at", "pk"):
        key = (rep.from_doctor_id, rep.to_doctor_id, rep.currency)
        mine = rep.from_doctor_id == doctor.pk
        rows.setdefault(key, {"out": mine, "other": rep.to_doctor if mine else rep.from_doctor, "currency": rep.currency,
                              "due": ZERO, "reports": [], "unclear": False})["reports"].append(rep)
    out = []
    for row in rows.values():
        row["pending"] = sum((rep.amount for rep in row["reports"]), ZERO)
        row["open"] = row["due"] - row["pending"]
        out.append(row)
    return sorted(out, key=lambda x: (not x["out"], x["other"].name, x["currency"]))


def _check_amount(amount, cur, most):
    """A positive amount the currency can hold (whole lek, euro/dollar cents), at most `most`."""
    from decimal import Decimal

    step = Decimal("1") if cur == "ALL" else Decimal("0.01")
    if amount is None or not amount.is_finite() or amount <= 0 or amount != amount.quantize(step):
        raise ValidationError(_("Type a positive amount in whole lek.") if cur == "ALL"
                              else _("Type a positive amount with at most two decimals."))
    if amount > most:
        raise ValidationError(_("That is more than is still open: %(most)s %(currency)s.")
                              % {"most": most, "currency": cur})


def _stale():
    return ValidationError(_("This form was already sent with other details, or it is out of date. Refresh the page "
                             "and try again."))


SEEN_SALT = "finance.mine_payment"


def form_seen(doctor, row, key):
    """The signed record of one "I paid this" form as the page drew it: acting doctor, other doctor, currency, page
    key and the open amount shown. Only ids and an amount, no patient. Read back by read_seen."""
    return signing.dumps([doctor.pk, row["other"].pk, row["currency"], key, str(row["open"])], salt=SEEN_SALT)


def read_seen(token, doctor, to_doctor_id, currency, key):
    """The open amount the doctor saw, if the token is this form's own (same acting doctor, line and key)."""
    try:
        d, other, cur, k, seen = signing.loads(token or "", salt=SEEN_SALT)
        seen = Decimal(seen)
    except (signing.BadSignature, ValueError, TypeError, InvalidOperation):
        raise _stale()
    if (d, other, cur, k) != (doctor.pk, to_doctor_id, currency, key):  # another doctor's tab, line or form
        raise _stale()
    return seen


def _same(request_key, doctor, to_doctor_id, currency, amount, seen=None):
    """The report already saved under this page key, or None. Sent again with other details (payer, receiver,
    currency, amount, or empty vs typed amount, or another open amount seen) is refused and the first report stays."""
    same = Report.objects.filter(request_key=request_key).first() if request_key else None
    if same and ((same.from_doctor_id, same.to_doctor_id, same.currency, same.full_balance)
                 != (doctor.pk, int(to_doctor_id), currency, amount is None)
                 or (amount is not None and amount != same.amount)
                 or (amount is None and seen is not None and seen != same.amount)):
        raise _stale()
    return same


def report(doctor, to_doctor_id, currency, amount, user, request_key=None, seen=None):
    """The doctor reports paying `amount` (None: all that is still open) of what they owe to_doctor in currency.
    seen (the page): the open amount the doctor was shown; an empty amount is refused when what is open is no longer
    that, so a report never says more (or less) than the doctor saw. The same page key with the same details (a
    double press or a retry) gives back the first report, even when what is open changed since."""
    if same := _same(request_key, doctor, to_doctor_id, currency, amount, seen):
        return same
    try:
        with transaction.atomic():
            _lock_pair(doctor.pk, to_doctor_id)
            if same := _same(request_key, doctor, to_doctor_id, currency, amount, seen):
                return same  # the other send of this page finished while this one waited for the lock
            line, unclear = _line(doctor.pk, to_doctor_id, currency)
            if line is None or line["closing"] <= 0:
                raise ValidationError(_("Nothing is owed to this doctor in this currency."))
            if unclear:
                raise ValidationError(_("Who this patient's own doctor is is not clear yet: ask the Owner to check it "
                                        "first."))
            most = line["closing"] - _pending(doctor.pk, to_doctor_id, currency)
            if amount is None and seen is not None and most != seen:
                raise ValidationError(_("What is open changed since the page was drawn: it is now %(most)s %(currency)s. "
                                        "Check it and press again.") % {"most": most, "currency": currency})
            value = most if amount is None else amount
            _check_amount(value, currency, most)
            return Report.objects.create(from_doctor=doctor, to_doctor_id=to_doctor_id, currency=currency,
                                         amount=value, full_balance=amount is None, due_at_report=line["closing"],
                                         terms=_terms(line), reported_by=user, request_key=request_key or None)
    except IntegrityError:
        same = _same(request_key, doctor, to_doctor_id, currency, amount, seen)
        if same is None:
            raise
        return same


def _decide(pk, user, doctor, allowed):
    """Lock the pair and the report; check who decides. doctor: the doctor whose code is open (None: the Owner)."""
    from apps.clinic.models import doctor_of

    first = Report.objects.filter(pk=pk).first()
    if first is None:
        raise PermissionDenied
    _lock_pair(first.from_doctor_id, first.to_doctor_id)
    rep = Report.objects.select_for_update().get(pk=pk)
    # the login is who is signed in; the acting doctor is whose code is open (a shared desk serves several doctors).
    # A login that belongs to the paying doctor (Doctor.user) never confirms or rejects, whatever code is open.
    payer_login = getattr(doctor_of(user), "pk", None) == rep.from_doctor_id
    if doctor is not None:
        role = ("payer" if doctor.pk == rep.from_doctor_id
                else "recipient" if doctor.pk == rep.to_doctor_id and not payer_login else None)
    else:
        payer = rep.reported_by_id == user.pk or payer_login
        role = "owner" if user.is_superuser and not payer else None
    if role not in allowed:
        raise PermissionDenied
    return rep, role


def confirm(pk, user, doctor=None):
    """The receiving doctor or the Owner confirms a pending report once: exactly one DoctorPayout, dated today. A retry
    of a confirmed report gives it back unchanged."""
    with transaction.atomic():
        rep, role = _decide(pk, user, doctor, ("recipient", "owner"))
        if rep.status == Report.Status.CONFIRMED:
            return rep
        if rep.status != PENDING:
            raise ValidationError(_("This report was withdrawn or rejected."))
        line, unclear = _locked_line(rep.from_doctor_id, rep.to_doctor_id, rep.currency)
        now = _terms(line)
        if line is None or unclear or not {tuple(t) for t in rep.terms} <= {tuple(t) for t in now}:
            raise ValidationError(_("What is owed changed since this was reported (a percentage, a patient's own doctor or a "
                                    "payment). Reject it and let the doctor report it again."))
        if rep.amount > line["closing"]:
            raise ValidationError(_("That is more than is still owed now: %(most)s %(currency)s.")
                                  % {"most": line["closing"], "currency": rep.currency})
        rep.payout = DoctorPayout.objects.create(
            from_doctor_id=rep.from_doctor_id, to_doctor_id=rep.to_doctor_id, amount=rep.amount,
            currency=rep.currency, date=timezone.localdate(), note=_("Reported by the doctor, confirmed"))
        rep.status, rep.confirmed_terms = Report.Status.CONFIRMED, now
        rep.decided_by, rep.decided_as, rep.decided_at = user, role, timezone.now()
        rep.save()
        return rep


def close(pk, user, doctor=None, *, withdraw):
    """The paying doctor withdraws, or the receiver or the Owner rejects, a pending report: no money moves."""
    with transaction.atomic():
        rep, role = _decide(pk, user, doctor, ("payer",) if withdraw else ("recipient", "owner"))
        status = Report.Status.WITHDRAWN if withdraw else Report.Status.REJECTED
        if rep.status == status:
            return rep
        if rep.status != PENDING:
            raise ValidationError(_("This report is no longer waiting."))
        rep.status, rep.decided_by, rep.decided_as, rep.decided_at = status, user, role, timezone.now()
        rep.save()
        return rep
