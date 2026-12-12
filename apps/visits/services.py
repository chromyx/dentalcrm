"""Visit rules: numbering, this patient's prices, filling visits from a preventiv, marking them done."""

from datetime import timedelta

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Max
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.core.models import ExchangeRate
from apps.quotations import totals as calc
from apps.quotations.models import QuotationVersion

from .models import Visit, VisitItem

OPEN = (Visit.Status.PROJECTED, Visit.Status.BOOKED)


def next_number(person):
    return (Visit.objects.filter(person=person).aggregate(n=Max("number"))["n"] or 0) + 1


def _list_price(service, currency, local=False):
    """Price-list prices are in EUR; for a visit in lek they are converted with today's rate. A local patient in lek
    pays the price list's lek price when it has one (owner, 2026-12-11)."""
    if currency == "EUR":
        return service.price
    rate = ExchangeRate.current()
    if local:
        return service.lek_price(rate.all_per_eur if rate else None)
    return None if rate is None else calc.rnd(service.price * rate.all_per_eur, "ALL")


def patient_prices(person, currency):
    """{service id: price} this patient was offered: accepted preventivs first, then sent ones, newest first."""
    rank = {QuotationVersion.Status.ACCEPTED: 0, QuotationVersion.Status.SENT: 1, QuotationVersion.Status.EXPIRED: 2}
    versions = (QuotationVersion.objects.filter(quotation__person=person, currency=currency, status__in=list(rank))
                .order_by("-created_at"))
    prices = {}
    for version in sorted(versions, key=lambda v: rank[v.status]):
        for line in version.lines.exclude(service=None).filter(is_included=False):
            prices.setdefault(line.service_id, line.unit_price)
    return prices


def price_data(person, currency, services_qs):
    """Name and price per treatment for the visit page: this patient's price if there is one, else the price list."""
    language = person.preferred_language or "it"
    own = patient_prices(person, currency)
    data = {}
    for s in services_qs:
        price = own.get(s.pk)
        if price is None:
            price = _list_price(s, currency, local=not person.international)
        data[str(s.pk)] = {"name": s.tr("name", language), "price": None if price is None else str(price),
                           "included": s.included, "own": s.pk in own}
    return data


@transaction.atomic
def save_visit(visit, rows, language=None, fill_prices=True):
    """Save the visit and its treatment rows together.
    rows: [{"id", "service", "name", "teeth", "quantity", "unit_price", "is_included", "delete"}].
    fill_prices=False (Klinika v2) keeps a row without a price empty instead of taking the price list's."""
    if visit.status == Visit.Status.DONE and visit.done_at is None:
        visit.done_at = timezone.now()
    elif visit.status != Visit.Status.DONE:
        visit.done_at = None
    visit.save()
    own = None
    for order, row in enumerate(rows):
        item = visit.items.filter(pk=row["id"]).first() if row.get("id") else None
        if row.get("delete"):
            if item:
                item.delete()
            continue
        item = item or VisitItem(visit=visit)
        service = row.get("service")
        teeth = row.get("teeth") or []
        if service is not None and item.service_id != service.pk:  # new row, or the treatment was changed
            item.service = service
            item.name = service.tr("name", language or visit.person.preferred_language or "it")
            if row.get("unit_price") is None and fill_prices:
                own = own if own is not None else patient_prices(visit.person, visit.currency)
                price = own.get(service.pk) or _list_price(service, visit.currency, local=not visit.person.international)
                if price is None:
                    raise ValidationError(_("Add the EUR → ALL exchange rate in Settings, or type the price."))
                row["unit_price"] = price
        if row.get("name"):
            item.name = row["name"][:200]
        item.teeth = teeth
        item.quantity = row.get("quantity") or len(teeth) or 1
        if row.get("unit_price") is not None or (not fill_prices and "unit_price" in row):
            item.unit_price = row["unit_price"]
        item.is_included = bool(row.get("is_included"))
        if "doctor" in row:  # pages without a doctor per row keep what Klinika saved
            item.doctor = row["doctor"]
        if "is_extra" in row:
            item.is_extra = row["is_extra"]
        item.order = order
        item.save()
    return visit


def _chosen(version):
    """What the patient goes ahead with: the accepted option, or the only one."""
    options = calc.compute(version)["options"]
    if len(options) > 1:
        if version.accepted_option_id is None:
            raise ValidationError(_("Mark the preventiv as accepted with the chosen option first."))
        return next(r for r in options if r["option"] and r["option"].pk == version.accepted_option_id)
    return options[0]


@transaction.atomic
def plan_from_quotation(version):
    """Create Visit 1 and Visit 2 (projected) for a sent or accepted preventiv: each is worth half of its
    promotional price. Visits that already exist for this preventiv are kept."""
    if version.status not in (QuotationVersion.Status.SENT, QuotationVersion.Status.ACCEPTED):
        raise ValidationError(_("Only a sent or accepted preventiv can fill in visits."))
    if version.visits.exists():
        raise ValidationError(_("The visits for this preventiv were already planned."))
    _chosen(version)  # an offer with options must say which one the patient took
    person = version.quotation.person
    taken = set(Visit.objects.filter(person=person).values_list("number", flat=True))
    created = []
    for number in (1, 2):
        if number in taken:
            continue
        created.append(Visit.objects.create(person=person, number=number, status=Visit.Status.PROJECTED,
                                            currency=version.currency, quotation_version=version, is_sample=person.is_sample))
    if not created:
        raise ValidationError(_("Visit 1 and visit 2 already exist: link them to this preventiv on each visit."))
    return created


def treatment_plan(person):
    """B6: the treatments of the patient's newest accepted preventiv (the chosen option), each with what is left to do.
    A line is done when finished visits hold the same treatment on its teeth (lines without teeth: as many times as
    its quantity). None when there is no accepted preventiv."""
    version = (QuotationVersion.objects.filter(quotation__person=person, quotation__archived_at__isnull=True,
                                               status=QuotationVersion.Status.ACCEPTED).order_by("-created_at").first())
    if version is None:
        return None
    try:
        chosen = _chosen(version)
    except ValidationError:
        return None
    done = {}  # service id -> teeth done, times done
    for item in VisitItem.objects.filter(visit__person=person, visit__status=Visit.Status.DONE,
                                         visit__archived_at__isnull=True, service__isnull=False):
        teeth, count = done.setdefault(item.service_id, (set(), [0]))
        teeth.update(str(t) for t in item.teeth or [])
        count[0] += item.quantity
    rows = []
    for line in chosen["lines"]:
        teeth, count = done.get(line.service_id, (set(), [0]))
        if line.teeth:
            left_teeth = [t for t in line.teeth if str(t) not in teeth]
            left = len(left_teeth)
        else:  # shortcut: two lines of the same treatment without teeth share one count
            left_teeth, left = [], max(line.quantity - count[0], 0)
        rows.append({"line": line, "left": left, "left_teeth": left_teeth, "done": left == 0})
    return {"version": version, "rows": rows, "left": sum(1 for r in rows if not r["done"])}


@transaction.atomic
def plan_line_to_visit(person, line):
    """Treatment plan → "+ Next visit": what is left of the line goes onto the patient's next open visit that has its
    own treatment rows (a visit priced as half of a preventiv is left alone); a new projected visit if there is none."""
    plan = treatment_plan(person)
    row = next((r for r in (plan or {}).get("rows", []) if r["line"].pk == line.pk), None)
    if row is None or row["done"]:
        raise ValidationError(_("Nothing left to do for this treatment."))
    visit = (Visit.objects.filter(person=person, status__in=OPEN, quotation_version__isnull=True)
             .order_by("date", "number").first())
    if visit is None:
        visit = Visit.objects.create(person=person, number=next_number(person), status=Visit.Status.PROJECTED,
                                     currency=line.version.currency, is_sample=person.is_sample)
    order = (visit.items.aggregate(m=Max("order"))["m"] or 0) + 1
    VisitItem.objects.create(visit=visit, service=line.service, name=line.name, teeth=row["left_teeth"],
                             quantity=row["left"], unit_price=line.unit_price, is_included=line.is_included, order=order)
    return visit


def mark_done(visit):
    visit.status = Visit.Status.DONE
    visit.done_at = timezone.now()
    if visit.date is None or visit.date > timezone.localdate():
        visit.date = timezone.localdate()
    visit.save()
    return visit


def for_today(days=14):
    """Visits coming up in the next days, and past ones not yet marked done (they need an update)."""
    today = timezone.localdate()
    open_visits = Visit.objects.filter(status__in=OPEN).select_related("person")
    upcoming = open_visits.filter(date__gte=today)
    if days:
        upcoming = upcoming.filter(date__lte=today + timedelta(days=days))
    to_update = list(open_visits.filter(date__lt=today).order_by("date"))
    for v in to_update:
        v.to_update = True
    return {"all": to_update + list(upcoming.order_by("date")), "to_update": to_update}


@transaction.atomic
def book(person, appointment, doctor=None):
    """Calendar → "+": the appointment goes into a new visit under the doctor, like Klinika's next appointment;
    coming that day, Klinika fills in that visit."""
    visit = Visit.objects.create(person=person, number=next_number(person), status=Visit.Status.PROJECTED, doctor=doctor,
                                 currency="EUR" if person.international else "ALL", is_sample=person.is_sample)
    appointment.visit = visit
    appointment.save()
    return appointment_saved(appointment)


@transaction.atomic
def move_appointment(appointment, day):
    """Calendar: an appointment dragged to another day keeps its time; the visit's dates follow."""
    from datetime import datetime

    local = timezone.localtime(appointment.starts_at)
    appointment.starts_at = timezone.make_aware(datetime.combine(day, local.time()))
    appointment.save()
    return appointment_saved(appointment)


def appointment_saved(appointment):
    """A new or moved appointment fills in the visit by itself: its dates span the appointments, and a projected
    visit with an appointment is booked."""
    visit = appointment.visit
    active = [a for a in visit.appointments.all() if a.status != "cancelled"]
    if not active:
        return visit
    first = min(timezone.localtime(a.starts_at).date() for a in active)
    last = max(timezone.localtime(a.starts_at).date() for a in active)
    changed = False
    if visit.date is None or first < visit.date:
        visit.date, changed = first, True
    if last > (visit.end_date or visit.date):
        visit.end_date, changed = last, True
    if visit.status == Visit.Status.PROJECTED:
        visit.status, changed = Visit.Status.BOOKED, True
    if changed:
        visit.save()
    return visit


def travel_saved(expense):
    """A flight to the clinic linked to a visit fills in the visit's first day, the flight home its last day
    (only when they are still empty: dates typed on the visit are never changed)."""
    visit = expense.visit
    if visit is None or expense.category != "flight":
        return expense
    if expense.direction == "arrival" and expense.ends_at and visit.date is None:
        visit.date = timezone.localtime(expense.ends_at).date()
        visit.save()
    elif expense.direction == "departure" and expense.starts_at and visit.end_date is None and visit.date:
        visit.end_date = timezone.localtime(expense.starts_at).date()
        visit.save()
    return expense


def calendar_week(monday, doctor=None, local_only=False):
    """Everything on the clinic's calendar for the week starting on `monday`, per day: visits (all day), arrivals and
    departures (flights, pickups), appointments, timed calls / video calls and Klinika check-ups that fall due, sorted
    by time. With a doctor: only that doctor's visits, appointments and check-ups (their schedule).
    local_only (Staff): without the calls, flights and pickups of the Admin work."""
    from datetime import time

    from apps.finance.models import Expense
    from apps.people.models import FollowUp

    from .models import Appointment

    days = [monday + timedelta(days=i) for i in range(7)]
    sunday = days[-1]
    grid = {d: {"date": d, "visits": [], "items": []} for d in days}
    visits = (Visit.objects.filter(date__isnull=False, date__lte=sunday).select_related("person")
              .exclude(end_date__lt=monday).exclude(end_date__isnull=True, date__lt=monday))
    appointments = (Appointment.objects.exclude(status="cancelled").select_related("visit__person", "visit__doctor")
                    .filter(starts_at__date__gte=monday, starts_at__date__lte=sunday))
    if doctor is not None:
        visits, appointments = visits.filter(doctor=doctor), appointments.filter(visit__doctor=doctor)
    for v in visits:
        for d in days:
            if v.date <= d <= (v.end_date or v.date):
                grid[d]["visits"].append(v)
    for a in appointments:
        local = timezone.localtime(a.starts_at)
        grid[local.date()]["items"].append({"time": local.time(), "kind": "appointment", "obj": a})
    checkups = FollowUp.objects.filter(status="open", rule_key__startswith="klinika", time__isnull=True,
                                       due_on__gte=monday, due_on__lte=sunday).select_related("person")
    if doctor is not None:  # a Klinika reminder belongs to the doctor of the visit that left it (klinika[-pay]:<visit>)
        mine = visits.model.objects.filter(doctor=doctor).values_list("pk", flat=True)
        checkups = checkups.filter(rule_key__in=[f"{kind}:{pk}" for pk in mine for kind in ("klinika", "klinika-pay")])
    for f in checkups:
        grid[f.due_on]["items"].append({"time": None, "kind": "checkup", "obj": f})
    if doctor is None and not local_only:  # calls, flights and pickups: the clinic's international work
        for f in (FollowUp.objects.filter(status="open", time__isnull=False, due_on__gte=monday, due_on__lte=sunday)
                  .select_related("person")):
            grid[f.due_on]["items"].append({"time": f.time, "kind": f.kind, "obj": f})
        travel = Expense.objects.exclude(status="cancelled").filter(category__in=["flight", "transfer"]).select_related("person")
        flights_in = set()
        for e in travel:
            moment = e.ends_at if (e.category == "flight" and e.direction == "arrival") else e.starts_at
            if moment is None:
                continue
            local = timezone.localtime(moment)
            if monday <= local.date() <= sunday:
                kind = "pickup" if e.category == "transfer" else ("lands" if e.direction == "arrival" else "departs")
                grid[local.date()]["items"].append({"time": local.time(), "kind": kind, "obj": e})
                if kind == "lands":
                    flights_in.add((e.person_id, local.date()))
        for day in grid.values():  # a visit starting today without a known flight still shows as an arrival
            for v in day["visits"]:  # (international patients only: local ones do not fly in)
                if (v.date == day["date"] and (v.person_id, v.date) not in flights_in and v.status != "done"
                        and v.person.international):
                    day["items"].append({"time": None, "kind": "arrives", "obj": v})
    for day in grid.values():
        day["items"].sort(key=lambda i: i["time"] or time.min)
    return [grid[d] for d in days]
