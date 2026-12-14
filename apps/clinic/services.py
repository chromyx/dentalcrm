"""Klinika rules (v2, 2026-12-12: work recorded now, priced later): the patient (name only is enough), the visit
(treatments, teeth, doctors, photos, next appointment, check-up), then "Calculate the total" with the payment and the
receipt. `register` still does all of it in one go for demo data."""

import calendar
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Count, Max
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.core.models import ClinicSettings
from apps.documents.services import store
from apps.finance.models import Payment
from apps.people.models import FollowUp, Person
from apps.quotations.templatetags.money import format_money
from apps.people.services import add_follow_up, make_patient
from apps.visits.models import Appointment, Visit
from apps.visits.services import appointment_saved, next_number, save_visit

from .models import Receipt


def _new_receipt(visit):
    """The next number of the year. The clinic settings row is locked as a queue, so two receptions saving at the
    same second never get the same number."""
    ClinicSettings.get()
    ClinicSettings.objects.select_for_update().get(pk=1)
    year = visit.date.year
    seq = (Receipt.objects.filter(year=year).aggregate(m=Max("seq"))["m"] or 0) + 1
    return Receipt.objects.create(visit=visit, year=year, seq=seq)


def new_patient(*, first_name, last_name="", phone="", allergies=""):
    """A new patient: only the name is needed, the rest can be filled in later (Klinika v2)."""
    if not (first_name or last_name):
        raise ValidationError(_("Write the patient's name."))
    person = Person.objects.create(first_name=first_name, last_name=last_name, phone=phone, allergies=allergies)
    make_patient(person)
    return person


@transaction.atomic
def record_visit(person, *, rows, doctor, date, currency, photos=(), photo_folder="xray", note="", next_at=None,
                 next_what="", remind_months=None, confirm=False, fill_prices=False):
    """Klinika v2: save what was done (treatments, teeth, doctors, note, photos, next appointment, check-up); prices
    are optional and a missing one stays missing. With confirm and every treatment priced, the total is confirmed at
    once (receipt included); otherwise the visit waits for "Calculate the total". No payment here. Returns the visit."""
    rows = [r for r in rows if r.get("name") or r.get("service")]
    if not rows:
        raise ValidationError(_("Add at least one treatment."))
    if not hasattr(person, "patient"):
        make_patient(person)
    visit = _booked_visit(person, date)
    if visit:  # they came for the appointment booked last time: that visit is the one done now
        visit.status, visit.currency, visit.doctor = Visit.Status.DONE, currency, doctor or visit.doctor
        visit.internal_note = "\n".join(t for t in (visit.internal_note, note) if t)
        for a in visit.appointments.filter(status=Appointment.Status.PLANNED):
            a.status = Appointment.Status.DONE
            a.save()
    else:
        visit = Visit(person=person, number=next_number(person), status=Visit.Status.DONE, date=date, currency=currency,
                      doctor=doctor, internal_note=note, is_sample=person.is_sample)
    visit.pricing = Visit.Pricing.AWAITING
    save_visit(visit, rows, language="sq", fill_prices=fill_prices)  # treatment names in Albanian, as on the receipt
    if confirm and not visit.missing_prices:
        _confirm(visit)
    for upload in photos:
        store(person, upload, photo_folder, visit=visit, date=date)
    if next_at:
        following = Visit(person=person, number=next_number(person), status=Visit.Status.PROJECTED, currency=currency,
                          doctor=doctor, is_sample=person.is_sample)
        following.save()
        appointment_saved(Appointment.objects.create(visit=following, starts_at=next_at, what=next_what))
    if remind_months:
        add_follow_up(person, months_later(date, remind_months), rule_key=f"klinika:{visit.pk}",
                      reason=_("Check-up after %(months)s months") % {"months": remind_months})
    return visit


def _confirm(visit):
    """Total confirmed: the visit counts as money from now on, and gets its receipt (once)."""
    visit.pricing = visit.pricing if visit.pricing == Visit.Pricing.FREE else Visit.Pricing.CONFIRMED
    visit.priced_at = visit.priced_at or timezone.now()
    visit.save()
    return Receipt.objects.filter(visit=visit).first() or _new_receipt(visit)


def _whole(amount, currency, what):
    if amount is not None and currency == "ALL" and amount != amount.to_integral_value():
        raise ValidationError(_("Lek amounts are whole numbers: write %(what)s without decimals.") % {"what": what})


@transaction.atomic
def price_and_pay(visit, *, prices=None, agreed_total=None, shares=None, extras=None, final_total=None, free=False,
                  paid=None, method=Payment.Method.CASH, pay_by=None, date=None, reprice=True, request_key=None):
    """Calculate the total and take a payment (Klinika v2). prices {item pk: price} for each treatment, or one
    agreed_total for all of them (shares {doctor: amount} when several doctors worked); extras replace the other costs
    (taxi, food, hotel…); final_total lower than the total leaves the difference as the discount; free asks nothing.
    The total is confirmed and the receipt made once. reprice=False only takes a payment on a confirmed visit.
    The payment is dated the day it is taken (date, else today), never the day of the work. The visit row is locked
    and request_key (sent again when an answer was lost) saves one press once. Returns the Receipt."""
    from apps.visits.models import VisitDoctorShare, VisitItem

    visit = Visit.objects.select_for_update().get(pk=visit.pk)
    if request_key and Payment.objects.filter(request_key=request_key).exists():
        return Receipt.objects.get(visit=visit)  # the same press again: already saved
    currency = visit.currency
    if reprice:
        if free:
            visit.pricing, visit.agreed_total, visit.discount = Visit.Pricing.FREE, None, 0
        else:
            _whole(agreed_total, currency, _("the total"))
            visit.pricing, visit.agreed_total, visit.discount = Visit.Pricing.CONFIRMED, agreed_total, 0
            for item in visit.items.all():
                if item.pk in (prices or {}) and not item.is_extra and item.unit_price != prices[item.pk]:
                    _whole(prices[item.pk], currency, _("the price"))
                    item.unit_price = prices[item.pk]
                    item.save()
            if extras is not None:
                for item in visit.items.filter(is_extra=True):
                    item.delete()
                for n, row in enumerate(extras):
                    _whole(row["unit_price"], currency, _("the price"))
                    VisitItem.objects.create(visit=visit, name=row["name"][:200], quantity=1, unit_price=row["unit_price"],
                                             is_extra=True, order=100 + n)
            visit.save()
            if visit.missing_prices:
                raise ValidationError(_("Write a price for every treatment, or one total for the whole visit."))
            visit.doctor_shares.all().delete()
            workers = {i.done_by for i in visit.items.all() if not i.is_extra and i.done_by is not None}
            if agreed_total is not None and len(workers) > 1:
                shares = {d: a for d, a in (shares or {}).items() if a}
                if set(shares) - workers or sum(shares.values(), Decimal("0")) != agreed_total:
                    raise ValidationError(_("Share the agreed total between the doctors: the parts must add up to %(total)s.")
                                          % {"total": format_money(agreed_total, currency, "sq")})
                for doctor, amount in shares.items():
                    _whole(amount, currency, _("each doctor's part"))
                    VisitDoctorShare.objects.create(visit=visit, doctor=doctor, amount=amount)
            if final_total is not None:
                _whole(final_total, currency, _("the final total"))
                if final_total > visit.subtotal:
                    raise ValidationError(_("The final total cannot be more than the total (%(total)s).")
                                          % {"total": format_money(visit.subtotal, currency, "sq")})
                visit.discount = visit.subtotal - final_total
    elif not visit.is_priced:
        raise ValidationError(_("Confirm the total first."))
    receipt = _confirm(visit)
    paid = paid or Decimal("0")
    _whole(paid, currency, _("the amount paid"))
    remaining = visit.total - paid_for(visit)
    if paid < 0:
        raise ValidationError(_("The amount paid cannot be negative."))
    if paid > remaining:  # more than the visit costs would overstate the cash and the doctors' earnings
        raise ValidationError(_("The amount paid is more than what is left to pay (%(total)s).")
                              % {"total": format_money(max(remaining, Decimal("0")), currency, "sq")})
    if paid:
        Payment.objects.create(person=visit.person, visit=visit, amount=paid, currency=currency, method=method,
                               date=date or timezone.localdate(), request_key=request_key or None,
                               is_sample=visit.person.is_sample)
        remaining -= paid
    if pay_by and remaining > 0:
        receipt.pay_by = pay_by
        receipt.save()
        add_follow_up(visit.person, pay_by, rule_key=f"klinika-pay:{visit.pk}",
                      reason=_("Pays the rest: %(amount)s") % {"amount": format_money(remaining, currency)})
    return receipt


@transaction.atomic
def pay_visits(person, amounts, *, method=Payment.Method.CASH, date=None, request_key=None, received=None):
    """One payment shared between the patient's visits that still owe (K06): amounts {visit: amount}. All or nothing:
    a line over what is left on its visit (also one another user closed meanwhile) saves no line, and so does an
    amount received {currency: amount} that the lines do not add up to (A11). Each visit gets its own Payment (same
    key + visit), so the visit, the patient's balance and the doctors' money all read it. Sent again with the same
    key, even at the same moment: saved once, and the second answer is the first one's payments (A10)."""
    from apps.finance.services import visit_money

    # Lock first, then look for the key: a second press waits here until the first is saved, then finds it.
    visits = {v.pk: v for v in Visit.objects.select_for_update().filter(person=person, pk__in=[v.pk for v in amounts])}
    if request_key:
        done = list(Payment.objects.filter(request_key__startswith=f"{request_key}:"))
        if done:
            return done
    made, lines = [], {}
    for visit_ref, amount in sorted(amounts.items(), key=lambda kv: kv[0].pk):
        if not amount:
            continue
        visit = visits[visit_ref.pk]
        money, currency = visit_money(visit), visit.amount_currency
        _whole(amount, currency, _("the amount paid"))
        if amount < 0 or money["remaining"] is None or amount > money["remaining"]:
            raise ValidationError(_("%(visit)s: the amount is more than what is left to pay (%(left)s).") % {
                "visit": visit.label, "left": format_money(money["remaining"] or Decimal("0"), currency, "sq")})
        lines[currency] = lines.get(currency, Decimal("0")) + amount
        made.append(Payment.objects.create(person=person, visit=visit, amount=amount, currency=currency, method=method,
                                           date=date or timezone.localdate(), is_sample=person.is_sample,
                                           request_key=f"{request_key}:{visit.pk}" if request_key else None))
    for currency, amount in (received or {}).items():
        if amount is not None and amount != lines.get(currency, Decimal("0")):
            raise ValidationError(_("Amount received %(received)s, but the lines add up to %(lines)s. Nothing was "
                                    "saved: make them the same.") % {
                "received": format_money(amount, currency, "sq"),
                "lines": format_money(lines.get(currency, Decimal("0")), currency, "sq")})
    if not made:
        raise ValidationError(_("Write how much goes to at least one visit."))
    return made


@transaction.atomic
def register(*, rows, doctor, date, currency, paid, method, person=None, first_name="", last_name="", phone="",
             allergies="", photos=(), photo_folder="xray", note="", next_at=None, next_what="", remind_months=None,
             pay_by=None, extras=(), final_total=None):
    """Everything in one go (sample and demo data, and pages that already know every price): the patient (new when
    person is None), the visit with prices from the price list where none is typed, the total, the payment and the
    receipt. Returns the Receipt."""
    if person is None:
        person = new_patient(first_name=first_name, last_name=last_name, phone=phone, allergies=allergies)
    visit = record_visit(person, rows=rows, doctor=doctor, date=date, currency=currency, photos=photos,
                         photo_folder=photo_folder, note=note, next_at=next_at, next_what=next_what,
                         remind_months=remind_months, fill_prices=True)
    return price_and_pay(visit, extras=list(extras), final_total=final_total, paid=paid, method=method, pay_by=pay_by,
                         date=date)


def _booked_visit(person, date):
    """A visit booked for that day with nothing done yet, or None."""
    if person.pk is None:
        return None
    return (Visit.objects.filter(person=person, date=date, status__in=[Visit.Status.PROJECTED, Visit.Status.BOOKED],
                                 items__isnull=True, receipt__isnull=True).order_by("number").first())


def still_to_pay(follow_up):
    """What is still owed on the visit a "pay the rest" reminder (klinika-pay:<visit>) belongs to, written in Albanian
    ("6.000 Lek"); "" when it has been paid."""
    visit = Visit.objects.filter(pk=follow_up.rule_key.split(":")[-1]).first()
    if visit is None:
        return ""
    remaining = visit.total - paid_for(visit)
    return format_money(remaining, visit.currency, "sq") if remaining > 0 else ""


def months_later(day, months):
    """The same day `months` later; a day the month does not have becomes its last day (31 Aug + 6 → 28/29 Feb)."""
    index = day.month - 1 + months
    year, month = day.year + index // 12, index % 12 + 1
    return day.replace(year=year, month=month, day=min(day.day, calendar.monthrange(year, month)[1]))


def next_appointment(person, after):
    """The patient's next planned appointment after `after` (printed on the receipt), or None."""
    return (Appointment.objects.filter(visit__person=person, status=Appointment.Status.PLANNED, starts_at__gt=after)
            .order_by("starts_at").first())


def today_appointments():
    """Today's appointments for the Klinika page, by time (cancelled ones left out)."""
    today = timezone.localdate()
    return (Appointment.objects.filter(starts_at__date=today).exclude(status=Appointment.Status.CANCELLED)
            .select_related("visit__person", "visit__doctor").annotate(n_items=Count("visit__items")).order_by("starts_at"))


def due_reminders():
    """Reminders left by Klinika (check-ups, the rest to pay) that are due (today or late) and not done yet."""
    return (FollowUp.objects.filter(rule_key__startswith="klinika", status=FollowUp.Status.OPEN,
                                    due_on__lte=timezone.localdate()).select_related("person").order_by("due_on"))


def paid_for(visit):
    """Paid at this visit, in the visit's currency (refunds taken off)."""
    from apps.finance.services import paid_on

    return paid_on(visit)


def today_receipts():
    return (Receipt.objects.filter(visit__date=timezone.localdate())
            .select_related("visit__person", "visit__doctor").prefetch_related("visit__items", "visit__payments")
            .order_by("-seq"))
