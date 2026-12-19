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
from apps.finance import ledger
from apps.finance.models import Payment
from apps.people.models import FollowUp, Person
from apps.quotations.templatetags.money import format_money
from apps.people.services import add_follow_up, make_patient
from apps.visits.models import Appointment, Visit
from apps.visits.services import next_number, save_appointment, save_visit

from .models import Receipt


def _new_receipt(visit):
    """The next number of the year. The clinic settings row is locked as a queue, so two receptions saving at the
    same second never get the same number."""
    ClinicSettings.get()
    ClinicSettings.objects.select_for_update().get(pk=1)
    year = (visit.date or timezone.localdate()).year  # an opening balance (people.importer) has no date
    seq = (Receipt.objects.filter(year=year).aggregate(m=Max("seq"))["m"] or 0) + 1
    return Receipt.objects.create(visit=visit, year=year, seq=seq)


def new_patient(*, first_name, last_name="", phone="", allergies="", consent_whatsapp=False):
    """A new patient: only the name is needed, the rest can be filled in later (Klinika v2)."""
    if not (first_name or last_name):
        raise ValidationError(_("Write the patient's name."))
    person = Person.objects.create(first_name=first_name, last_name=last_name, phone=phone, allergies=allergies,
                                   consent_whatsapp=consent_whatsapp)
    make_patient(person)
    return person


@transaction.atomic
def record_visit(person, *, rows, doctor, date, currency, photos=(), photo_folder="xray", note="", next_at=None,
                 next_what="", next_chair=None, remind_months=None, confirm=False, fill_prices=False, booking="", registration_key=None, digest="",
                 ortho=None):
    """Klinika v2: save what was done (treatments, teeth, doctors, note, photos, next appointment, check-up); prices
    are optional and a missing one stays missing. With confirm and every treatment priced, the total is confirmed at
    once (receipt included); otherwise the visit waits for "Calculate the total". No payment here. Returns the visit."""
    rows = [r for r in rows if r.get("name") or r.get("service")]
    if not rows:
        raise ValidationError(_("Add at least one treatment."))
    if not hasattr(person, "patient"):
        make_patient(person)
    Person.objects.select_for_update().get(pk=person.pk)
    if registration_key:
        prior = Visit.all_objects.filter(registration_key=registration_key).first()
        if prior:
            if prior.person_id != person.pk or prior.registration_digest != digest or not Visit.objects.filter(pk=prior.pk).exists():
                raise ValidationError(_("This form was already saved. Open the visit to review it."))
            return prior
    appointment = _selected_booking(person, date, booking)
    visit = appointment.visit if appointment else None
    if visit:  # they came for the appointment booked last time: that visit is the one done now
        visit.status, visit.currency, visit.doctor = Visit.Status.DONE, currency, doctor or visit.doctor
        visit.internal_note = "\n".join(t for t in (visit.internal_note, note) if t)
        appointment.status = Appointment.Status.DONE
        appointment.save()
    else:
        visit = Visit(person=person, number=next_number(person), status=Visit.Status.DONE, date=date, currency=currency,
                      doctor=doctor, internal_note=note, is_sample=person.is_sample)
    visit.registration_key = registration_key
    visit.registration_digest = digest
    visit.pricing = Visit.Pricing.AWAITING
    save_visit(visit, rows, language="sq", fill_prices=fill_prices)  # treatment names in Albanian, as on the receipt
    if ortho is not None:  # a row of the orthodontic chart
        from apps.visits.models import OrthoNote

        OrthoNote.objects.update_or_create(visit=visit, defaults=ortho)
    if confirm and not visit.missing_prices:
        _confirm(visit)
    for upload in photos:
        store(person, upload, photo_folder, visit=visit, date=date)
    if next_at:
        following = Visit(person=person, number=next_number(person), status=Visit.Status.PROJECTED, currency=currency,
                          doctor=doctor, is_sample=person.is_sample)
        following.save()
        save_appointment(Appointment(visit=following, starts_at=next_at, what=next_what, chair=next_chair))  # K1b: never a double booking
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
                  paid=None, method=Payment.Method.CASH, pay_by=None, date=None, reprice=True, request_key=None,
                  confirm_duplicate=False, expect=None, dry_run=False):
    """Calculate the total and take a payment (Klinika v2). prices {item pk: price} for each treatment, or one
    agreed_total for all of them (shares {doctor: amount} when several doctors worked); extras replace the other costs
    (taxi, food, hotel…); final_total lower than the total leaves the difference as the discount; free asks nothing.
    The total is confirmed and the receipt made once. reprice=False only takes a payment on a confirmed visit.
    The payment is dated the day it is taken (date, else today), never the day of the work. The visit row is locked
    and request_key (sent again when an answer was lost) saves one press once. F1c: the payment is posted through
    finance.ledger (locks patient → visit → day, the 10-minute look-alike warning unless confirm_duplicate, a key bound
    to its patient and visit); a refused payment saves nothing, the new total included. Returns the Receipt.
    F1c review: dry_run checks it all and undoes it, returning {"plan", "duplicate"} for the page's check; Save sends
    that plan back as `expect`, compared under the locks (anything else: ledger.Changed, nothing saved)."""
    from apps.visits.models import VisitDoctorShare, VisitItem

    ledger._lock_person(visit.person)
    visit = Visit.objects.select_for_update().get(pk=visit.pk)
    if same := ledger.same_request(visit.person, request_key, paid or 0, visit.amount_currency, method):  # pressed again
        if same.visit_id != visit.pk:
            raise ValidationError(_("This page was already used for another visit. Open the visit again."))
        return Receipt.objects.get(visit=visit)
    currency = visit.currency
    if reprice:
        if free:
            visit.pricing, visit.agreed_total, visit.discount = Visit.Pricing.FREE, None, 0
        else:
            _whole(agreed_total, currency, _("the total"))
            # the discount stays: an old final-total cut or a refund (ledger.refund_service) must survive a later payment
            visit.pricing, visit.agreed_total = Visit.Pricing.CONFIRMED, agreed_total
            for item in visit.items.all():
                if item.pk in (prices or {}) and not item.is_extra and item.unit_price != prices[item.pk]:
                    _whole(prices[item.pk], currency, _("the price"))
                    item.unit_price = prices[item.pk]
                    item.save()
            if extras is not None:
                # L1 review: a line billed from a recorded cost keeps its row (and its link), matched by name
                linked = list(visit.items.filter(is_extra=True, cost__isnull=False))
                for item in visit.items.filter(is_extra=True, cost__isnull=True):
                    item.delete()
                for n, row in enumerate(extras):
                    _whole(row["unit_price"], currency, _("the price"))
                    item = next((i for i in linked if i.name == row["name"][:200]), None)
                    if item is None:
                        VisitItem.objects.create(visit=visit, name=row["name"][:200], quantity=1,
                                                 unit_price=row["unit_price"], is_extra=True, order=100 + n)
                        continue
                    linked.remove(item)
                    item.unit_price, item.order = row["unit_price"], 100 + n
                    item.save()
                if linked:
                    linked[0].delete()  # refused: it came from a recorded cost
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
    plan = {"visit": visit.pk, "day": str(date or timezone.localdate()), "currency": visit.amount_currency,
            "total": str(visit.total), "left": str(remaining), "paid": str(ledger.rnd(paid, visit.amount_currency))}
    if dry_run:  # the page's check: what Save would do, then every change of this call undone
        _day_open(plan["day"])
        duplicate = bool(paid and ledger.duplicates(visit.person, ledger.rnd(paid, currency), currency))
        transaction.set_rollback(True)  # the last step: no query may run after it
        return {"plan": plan, "duplicate": duplicate}
    if expect is not None and plan != expect:
        raise ledger.Changed(_("Something changed after the check. Look at the new check and save again."))
    if paid:  # never more than is left (checked above, under the locks): all of it goes on the visit, no credit
        ledger.post(visit.person, paid, visit.amount_currency, visit=visit, method=method, date=date,
                    request_key=request_key, confirm_duplicate=confirm_duplicate)
        remaining -= paid
    if pay_by and remaining > 0:
        receipt.pay_by = pay_by
        receipt.save()
        add_follow_up(visit.person, pay_by, rule_key=f"klinika-pay:{visit.pk}",
                      reason=_("Pays the rest: %(amount)s") % {"amount": format_money(remaining, currency)})
    return receipt


def _day_open(day):
    """The check says it at once when the day's cash is already closed (Save would be refused the same way)."""
    from datetime import date as Date

    from apps.finance.models import closed_days

    if closed_days({Date.fromisoformat(day)}):
        raise ValidationError(_("That day is closed: its payments can no longer change."))


def _debt_lines(person, amounts, totals):
    """The lines of "Pay what is owed", checked: [(visit, amount, currency, left)]. Every typed line counts, also one for
    a visit another desk has just paid (refused, never dropped); `totals` {currency: amount received} must be what the
    lines add up to, and never more than is owed (the rest belongs on the Money tab, as credit)."""
    from apps.finance.services import visit_money

    visits = {v.pk: v for v in Visit.objects.select_for_update().filter(
        person=person, archived_at__isnull=True, pk__in=[v.pk for v in amounts]).order_by("pk")}
    lines = []
    for visit_ref, amount in sorted(amounts.items(), key=lambda kv: kv[0].pk):
        if not amount:
            continue
        visit = visits.get(visit_ref.pk)
        if visit is None:
            raise ValidationError(_("A visit on this page is no longer there. Open the page again: nothing was saved."))
        money, currency = visit_money(visit), visit.amount_currency
        if visit.status != Visit.Status.DONE:  # K1a recheck: a planned visit owes nothing yet (prepay: Money tab)
            money = dict(money, remaining=None)
        _whole(amount, currency, _("the amount paid"))
        if amount < 0 or money["remaining"] is None or amount > money["remaining"]:
            raise ValidationError(_("%(visit)s: the amount is more than what is left to pay (%(left)s). Nothing was "
                                    "saved: look at the lines again.") % {
                "visit": visit.label, "left": format_money(max(money["remaining"] or Decimal("0"), Decimal("0")), currency, "sq")})
        lines.append((visit, ledger.rnd(amount, currency), currency, money["remaining"]))
    for currency, received in sorted((totals or {}).items()):
        if not received:
            continue
        owed = ledger.balances(person).get(currency, {}).get("remaining", Decimal("0"))
        if received > owed:
            raise ValidationError(_("%(received)s is more than the %(owed)s owed. Nothing was saved: take it on the Money "
                                    "tab (+ Payment), where the rest stays as the patient's credit.") % {
                "received": format_money(received, currency, "sq"), "owed": format_money(max(owed, Decimal("0")), currency, "sq")})
        on_lines = sum((a for _v, a, c, _l in lines if c == currency), Decimal("0"))
        if on_lines != received:
            raise ValidationError(_("The lines add up to %(lines)s, not the %(received)s received. Nothing was saved: "
                                    "make them match, or clear the amount received.") % {
                "lines": format_money(on_lines, currency, "sq"), "received": format_money(received, currency, "sq")})
    if not lines:
        raise ValidationError(_("Write how much goes to at least one visit."))
    return lines


@transaction.atomic
def pay_visits(person, amounts, *, totals=None, method=Payment.Method.CASH, date=None, request_key=None,
               confirm_duplicate=False, expect=None, dry_run=False):
    """One payment shared between the patient's visits that still owe (K06): amounts {visit: amount}, totals
    {currency: amount received} when typed (_debt_lines). All or nothing. Each visit gets its own Payment (same key +
    visit), so the visit, the patient's balance and the doctors' money all read it. Sent again with the same key:
    saved once. F1c: posted through finance.ledger (patient → visits by number → day); a line that looks like a
    payment of the last 10 minutes asks first (confirm_duplicate), for the whole split at once. dry_run returns
    {"plan", "duplicate"} for the page's check; Save sends the plan back as `expect`, compared under the locks."""
    ledger._lock_person(person)
    if request_key and not dry_run:
        same = Payment.all_objects.filter(request_key__startswith=f"{request_key}:")
        if same.exclude(person=person).exists():
            raise ValidationError(_("This page was already used for another patient. Open the payment page again."))
        if same.exists():
            if {p.request_key.rsplit(":", 1)[1]: p.amount for p in same} != {str(v.pk): a for v, a in amounts.items() if a}:
                raise ValidationError(_("This page was already saved with another amount. Open it again to see what was saved."))
            if any(p.method != method for p in same):  # Q1 closure: Back, another method chosen, the old key
                raise ValidationError(_("This form was already sent with other details, or it is out of date. Refresh "
                                        "the page and try again."))
            return list(same.order_by("pk"))
    lines = _debt_lines(person, amounts, totals)
    plan = {"day": str(date or timezone.localdate()), "totals": {c: str(t) for c, t in sorted((totals or {}).items()) if t},
            "lines": [[v.pk, str(a), c, str(left)] for v, a, c, left in lines]}
    duplicate = any(ledger.duplicates(person, a, c) for _v, a, c, _l in lines)
    if dry_run:
        _day_open(plan["day"])
        return {"plan": plan, "duplicate": duplicate}
    if expect is not None and plan != expect:
        raise ledger.Changed(_("Something changed after the check. Look at the new check and save again."))
    if duplicate and not confirm_duplicate:
        raise ledger.Duplicate(_("The same amount was taken from this patient a few minutes ago. Is this a second payment?"))
    return [ledger.post(person, amount, currency, visit=visit, method=method, date=date, confirm_duplicate=True,
                        request_key=f"{request_key}:{visit.pk}" if request_key else None)
            for visit, amount, currency, _left in lines]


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


def available_bookings(person, day):
    return Appointment.objects.filter(
        visit__in=Visit.objects.filter(person=person, date=day, items__isnull=True, receipt__isnull=True,
                                      status__in=[Visit.Status.PROJECTED, Visit.Status.BOOKED]),
        starts_at__date=day, status=Appointment.Status.PLANNED,
    ).order_by("starts_at")


def booking_version(appointment):
    return f"{appointment.pk}:{appointment.updated_at.isoformat()}:{appointment.visit.updated_at.isoformat()}"


def _selected_booking(person, day, selected):
    if selected == "new":
        return None
    options = available_bookings(person, day).select_related("visit").select_for_update()
    if selected in ("", "auto"):
        matches = list(options[:2])
        if len(matches) < 2:
            return matches[0] if matches else None
    else:
        for appointment in options:
            if booking_version(appointment) == selected:
                return appointment
    raise ValidationError(_("Check the appointment and select it again."))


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
