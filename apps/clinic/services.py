"""Klinika rules: register a patient's visit in one go (patient, treatments, payment, photos, receipt, next
appointment, check-up reminder)."""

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


@transaction.atomic
def register(*, rows, doctor, date, currency, paid, method, person=None, first_name="", last_name="", phone="", allergies="",
             photos=(), photo_folder="xray", note="", next_at=None, next_what="", remind_months=None, pay_by=None,
             extras=(), final_total=None):
    """Save a finished visit and its receipt. A new patient is created when person is None.
    rows: [{"service": Service or None, "name": str, "teeth": [int], "quantity": int or None, "unit_price": Decimal}].
    next_at books the next appointment (a new visit); remind_months leaves a check-up follow-up; pay_by (when they
    still owe) is printed on the receipt and leaves a "pay the rest" follow-up. extras: other costs (taxi, food,
    hotel…) as rows with is_extra. final_total, lower than the total, leaves the difference as the visit's discount
    (5.500 → 4.999: discount 501). Returns the Receipt."""
    rows = [r for r in rows if r.get("name") or r.get("service")]
    if not rows:
        raise ValidationError(_("Add at least one treatment."))
    if person is None:
        if not (first_name or last_name):
            raise ValidationError(_("Write the patient's name."))
        person = Person.objects.create(first_name=first_name, last_name=last_name, phone=phone, allergies=allergies)
        make_patient(person)
    elif not hasattr(person, "patient"):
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
    save_visit(visit, [*rows, *extras], language="sq")  # treatment names in Albanian, as on the receipt
    if final_total is not None:
        if currency == "ALL" and final_total != final_total.to_integral_value():
            raise ValidationError(_("Lek amounts are whole numbers: write the final total without decimals."))
        if final_total > visit.subtotal:
            raise ValidationError(_("The final total cannot be more than the total (%(total)s).")
                                  % {"total": format_money(visit.subtotal, currency, "sq")})
        visit.discount = visit.subtotal - final_total
        visit.save()
    paid = paid or Decimal("0")
    if paid < 0:
        raise ValidationError(_("The amount paid cannot be negative."))
    if paid > visit.total:  # more than the visit costs would overstate the cash and the doctors' earnings
        raise ValidationError(_("The amount paid is more than the total (%(total)s).")
                              % {"total": format_money(visit.total, currency, "sq")})
    if paid:
        Payment.objects.create(person=person, visit=visit, amount=paid, currency=currency, date=date, method=method,
                               is_sample=person.is_sample)
    for upload in photos:
        store(person, upload, photo_folder, visit=visit, date=date)
    receipt = _new_receipt(visit)
    remaining = visit.total - paid_for(visit)
    if pay_by and remaining > 0:
        receipt.pay_by = pay_by
        receipt.save()
        add_follow_up(person, pay_by, rule_key=f"klinika-pay:{visit.pk}",
                      reason=_("Pays the rest: %(amount)s") % {"amount": format_money(remaining, visit.currency)})
    if next_at:
        following = Visit(person=person, number=next_number(person), status=Visit.Status.PROJECTED, currency=currency,
                          doctor=doctor, is_sample=person.is_sample)
        following.save()
        appointment_saved(Appointment.objects.create(visit=following, starts_at=next_at, what=next_what))
    if remind_months:
        add_follow_up(person, months_later(date, remind_months), rule_key=f"klinika:{visit.pk}",
                      reason=_("Check-up after %(months)s months") % {"months": remind_months})
    return receipt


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
    total = Decimal("0")
    for p in visit.payments.filter(status=Payment.Status.PAID, currency=visit.currency):
        total += -p.amount if p.kind == Payment.Kind.REFUND else p.amount
    return total


def today_receipts():
    return (Receipt.objects.filter(visit__date=timezone.localdate())
            .select_related("visit__person", "visit__doctor").prefetch_related("visit__items", "visit__payments")
            .order_by("-seq"))
