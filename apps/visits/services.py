"""Visit rules: numbering, this patient's prices, filling visits from a preventiv, marking them done."""

from datetime import date, timedelta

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
    from apps.finance import ledger

    if visit.person_id:  # F3b: the patient first, like payments, so a confirmation between doctors reads a settled file
        ledger._lock_person(visit.person)
    check_new_doctor(visit)  # K1b: another doctor only where that doctor is free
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
        if "note" in row:  # pages without a note per row keep the saved one
            item.note = row["note"]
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


# ---------- K1b: one calendar without double bookings ----------
CAL_LOCK = 0x4B43  # namespace of the calendar's advisory locks (patient, doctor, chair)


def version(appointment):
    """What a page remembers of the appointment it showed: a save from an older page is refused (two desks)."""
    return str(int(appointment.updated_at.timestamp() * 1_000_000)) if appointment.pk and appointment.updated_at else ""


def clashes(appointment):
    """The planned appointments overlapping this one on its patient, its visit's doctor or its chair. Cancelled,
    done and no-show appointments free their time."""
    from datetime import timedelta

    from django.db.models import DateTimeField, DurationField, ExpressionWrapper, F, Q

    from .models import Appointment

    visit = appointment.visit
    who = Q(visit__person_id=visit.person_id)
    if visit.doctor_id:
        who |= Q(visit__doctor_id=visit.doctor_id)
    if appointment.chair_id:
        who |= Q(chair_id=appointment.chair_id)
    length = ExpressionWrapper(F("duration_minutes") * timedelta(minutes=1), output_field=DurationField())
    end = appointment.starts_at + timedelta(minutes=appointment.duration_minutes)
    found = (Appointment.objects.filter(who, status=Appointment.Status.PLANNED, starts_at__lt=end,
                                        visit__archived_at__isnull=True)
             .annotate(ends=ExpressionWrapper(F("starts_at") + length, output_field=DateTimeField()))
             .filter(ends__gt=appointment.starts_at).select_related("visit", "chair"))
    return list(found.exclude(pk=appointment.pk) if appointment.pk else found)


def _clash_text(appointment, others):
    visit, parts = appointment.visit, []
    for other in others:
        what = (_("the patient") if other.visit.person_id == visit.person_id else
                _("the doctor") if visit.doctor_id and other.visit.doctor_id == visit.doctor_id else _("the chair"))
        start = timezone.localtime(other.starts_at)
        parts.append(f"{start:%d.%m %H:%M}–{timezone.localtime(other.ends_at):%H:%M} ({what})")
    return _("This time overlaps another planned appointment: %(list)s. Choose another time, doctor or chair. Nothing "
             "was saved.") % {"list": ", ".join(parts)}


def _calendar_lock(keys):
    """The calendar's advisory locks (until the transaction ends), always in the same order so two desks never deadlock."""
    import zlib

    from django.db import connection

    with connection.cursor() as cursor:
        for key in sorted(keys):
            cursor.execute("SELECT pg_advisory_xact_lock(%s, %s)", [CAL_LOCK, zlib.crc32(key.encode()) - 2**31])


def check_new_doctor(visit):
    """K1b: a visit given to another doctor keeps its planned appointments only if that doctor is free and at work at
    those times (under the patient's and the new doctor's calendar locks); otherwise nothing is saved."""
    from apps.clinic import hours

    old = Visit.all_objects.filter(pk=visit.pk).values_list("doctor_id", flat=True).first() if visit.pk else None
    if not visit.pk or not visit.doctor_id or visit.doctor_id == old:
        return
    _calendar_lock({f"doctor:{visit.doctor_id}", f"person:{visit.person_id}"})
    for appointment in visit.appointments.filter(status="planned"):
        appointment.visit = visit  # as it will be: with the new doctor
        if others := clashes(appointment):
            raise ValidationError(_clash_text(appointment, others))
        hours.check(visit.doctor, appointment.starts_at, appointment.duration_minutes)


@transaction.atomic
def save_appointment(appointment, page_version=None, agreed=False):
    """Every way an appointment is booked, moved, edited, cancelled or planned again. Under the calendar locks of its
    patient, doctor and chair (two desks booking the same time wait for each other, then the second sees the first):
    a planned appointment never overlaps another one of the same patient, doctor or chair. A page opened before
    someone else changed this appointment saves nothing (page_version). Outside the doctor's hours or during an
    absence it is refused (hours.OutsideHours) unless the doctor agreed (ID6). Returns the visit."""
    from apps.clinic import hours

    from .models import Appointment

    visit, current = appointment.visit, None
    _calendar_lock({f"person:{visit.person_id}"} | ({f"doctor:{visit.doctor_id}"} if visit.doctor_id else set()) | (
        {f"chair:{appointment.chair_id}"} if appointment.chair_id else set()))
    from apps.people.models import Person

    if Person.all_objects.filter(pk=visit.person_id, merged_into__isnull=False).exists():  # merged while this desk waited
        raise ValidationError(_("This file was merged into another one. Open the patient again: nothing was saved."))
    if Visit.all_objects.filter(pk=visit.pk).exclude(doctor_id=visit.doctor_id).exists():  # another desk changed the doctor
        raise ValidationError(_("Someone changed this appointment meanwhile. Open it again: nothing was saved."))
    if appointment.pk:
        current = Appointment.objects.select_for_update().get(pk=appointment.pk)
        if page_version is not None and version(current) != page_version:
            raise ValidationError(_("Someone changed this appointment meanwhile. Open it again: nothing was saved."))
    if appointment.status == Appointment.Status.PLANNED and (others := clashes(appointment)):
        raise ValidationError(_clash_text(appointment, others))
    kept = (current and current.status == Appointment.Status.PLANNED and appointment.starts_at >= current.starts_at
            and appointment.ends_at <= current.ends_at)  # its own time, or less of it: already settled
    if appointment.status == Appointment.Status.PLANNED and not agreed and not kept:
        hours.check(visit.doctor, appointment.starts_at, appointment.duration_minutes)
    appointment.save()
    return appointment_saved(appointment)


@transaction.atomic
def book(person, appointment, doctor=None, agreed=False):
    """Calendar → "+": the appointment goes into a new visit under the doctor, like Klinika's next appointment;
    coming that day, Klinika fills in that visit. A clash saves neither."""
    visit = Visit.objects.create(person=person, number=next_number(person), status=Visit.Status.PROJECTED, doctor=doctor,
                                 currency="EUR" if person.international else "ALL", is_sample=person.is_sample)
    appointment.visit = visit
    return save_appointment(appointment, agreed=agreed)


@transaction.atomic
def move_appointment(appointment, day):
    """Calendar: an appointment dragged to another day keeps its time; the visit's dates follow. A clash: not moved."""
    from datetime import datetime

    local = timezone.localtime(appointment.starts_at)
    appointment.starts_at = timezone.make_aware(datetime.combine(day, local.time()))
    return save_appointment(appointment)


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
    local_only (Staff): without the calls, flights and pickups of the Admin work. Flights and pickups show only while
    Travel is on, calls with people who are only a lead only while Leads is."""
    from datetime import time

    from apps.finance.models import Expense
    from apps.core import modules
    from apps.people.access import leads_if_on
    from apps.people.models import FollowUp

    from .models import Appointment

    days = [monday + timedelta(days=i) for i in range(7)]
    sunday = days[-1]
    grid = {d: {"date": d, "visits": [], "items": []} for d in days}
    visits = (Visit.objects.filter(date__isnull=False, date__lte=sunday).select_related("person")
              .exclude(end_date__lt=monday).exclude(end_date__isnull=True, date__lt=monday))
    appointments = (Appointment.objects.exclude(status="cancelled").select_related("visit__person", "visit__doctor", "chair")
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
        for f in leads_if_on(FollowUp.objects.filter(status="open", time__isnull=False, due_on__gte=monday,
                                                     due_on__lte=sunday).select_related("person"), "person__"):
            grid[f.due_on]["items"].append({"time": f.time, "kind": f.kind, "obj": f})
        travel_on = modules.on("travel")
        travel = Expense.objects.exclude(status="cancelled").filter(category__in=["flight", "transfer"]).select_related("person")
        flights_in = set()
        for e in travel if travel_on else travel.none():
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
                if (travel_on and v.date == day["date"] and (v.person_id, v.date) not in flights_in and v.status != "done"
                        and v.person.international):
                    day["items"].append({"time": None, "kind": "arrives", "obj": v})
    for day in grid.values():
        scheduled = {item["obj"].visit_id for item in day["items"] if item["kind"] == "appointment"}
        day["unscheduled"] = [v for v in day["visits"] if v.pk not in scheduled]
        day["items"].sort(key=lambda i: i["time"] or time.min)
    return [grid[d] for d in days]


# ---------- K1a: an optional treatment plan in phases (F3b_cutoff_K1a.md) ----------
# The plan holds no price and makes no charge: money is read from its visits (finance.services.visit_money), so a
# proposal, an acceptance or a link changes nothing anyone owes. A visit is in one phase at most (Visit.phase), so it
# is never counted twice. Statuses change by hand only: no booking, payment or import completes anything.

def _phase_titles(text):
    return [line.strip()[:200] for line in (text or "").splitlines() if line.strip()]


def _same_plan(same, person, title, titles):
    """The plan an earlier press of this page made, if this press sent the same; another payload is refused."""
    if same.person_id != person.pk:
        raise ValidationError(_("This page was already used for another patient. Open it again."))
    first = list(same.phases.order_by("order", "id").values_list("title", flat=True)[:len(titles)])
    if same.title != (title or "").strip()[:200] or first != titles:
        raise ValidationError(_("This page was already saved with other details. Open it again."))
    return same


@transaction.atomic
def new_treatment_plan(person, title, phases_text, request_key=None):
    """A plan with its phases (one per line, at least one). The same page key gives back the first plan; the same
    key with another title or other phases is refused (K1a recheck)."""
    from .models import PlanPhase, TreatmentPlan

    titles = _phase_titles(phases_text)
    if request_key and (same := TreatmentPlan.objects.filter(request_key=request_key).first()):
        return _same_plan(same, person, title, titles)
    if not (title or "").strip() or not titles:
        raise ValidationError(_("Write a title and at least one phase."))
    from apps.finance import ledger

    ledger._lock_person(person)  # two presses of one page: the second finds the first plan
    if request_key and (same := TreatmentPlan.objects.filter(request_key=request_key).first()):
        return _same_plan(same, person, title, titles)
    plan = TreatmentPlan.objects.create(person=person, title=title.strip()[:200], request_key=request_key or None)
    for order, phase in enumerate(titles, 1):
        PlanPhase.objects.create(plan=plan, title=phase, order=order)
    return plan


@transaction.atomic
def add_phase(plan, title, request_key=None):
    """One more phase at the end. K1a recheck: each rendered "+ Phase" form has its own key, so a second press (or a
    retry) of the same form gives back the first phase; the same key with another title or plan is refused. Patient,
    then plan locked, so two desks adding at once get different, ordered places. Later phases may share a name."""
    from apps.finance import ledger

    from .models import PlanPhase, TreatmentPlan

    title = (title or "").strip()[:200]
    if not title:
        raise ValidationError(_("Write the phase."))
    ledger._lock_person(plan.person)  # patient → plan → visits, the order of link_visit and payments
    plan = TreatmentPlan.objects.select_for_update().get(pk=plan.pk)
    if request_key and (same := PlanPhase.objects.filter(request_key=request_key).first()):
        if same.plan_id != plan.pk or same.title != title:
            raise ValidationError(_("This page was already saved with other details. Open it again."))
        return same
    last = plan.phases.aggregate(m=Max("order"))["m"] or 0
    return PlanPhase.objects.create(plan=plan, title=title, order=last + 1, request_key=request_key or None)


NEXT_STATUS = {"accept": ("proposed", "accepted"), "complete": ("accepted", "completed"), "reopen": ("completed", "accepted")}


@transaction.atomic
def set_phase_status(phase, action):
    """Proposed → accepted → completed, and completed → accepted to reopen. By hand only; pressed twice: no change."""
    from .models import PlanPhase

    before, after = NEXT_STATUS[action]
    phase = PlanPhase.objects.select_for_update().get(pk=phase.pk)
    if phase.status == after:
        return phase
    if phase.status != before:
        raise ValidationError(_("This phase changed meanwhile. Look at it again."))
    phase.status = after
    phase.save()
    return phase


@transaction.atomic
def link_visit(phase, visit_pk):
    """An existing visit of the plan's patient joins the phase as it is (treatments, doctor, date, prices untouched).
    Another patient's visit is refused; a visit already in another phase too (remove it there first)."""
    from apps.finance import ledger

    person = phase.plan.person
    ledger._lock_person(person)  # patient, then visit: the order of payments and visit saves
    visit = Visit.objects.select_for_update().filter(pk=visit_pk, person=person).first()
    if visit is None:
        raise ValidationError(_("That visit is not one of this patient's."))
    if visit.phase_id == phase.pk:
        return visit  # pressed twice, or two desks at once: linked once
    if visit.phase_id:
        raise ValidationError(_("That visit is already in another phase: remove it there first."))
    visit.phase = phase
    visit.save(update_fields=["phase", "updated_at"])
    return visit


@transaction.atomic
def unlink_visit(phase, visit_pk):
    from apps.finance import ledger

    ledger._lock_person(phase.plan.person)
    visit = Visit.objects.select_for_update().filter(pk=visit_pk, phase=phase).first()
    if visit is not None:
        visit.phase = None
        visit.save(update_fields=["phase", "updated_at"])
    return visit


def plan_progress(plan, visits):
    """What the Visits tab shows for one plan. visits: the patient's visits with .money (visit_money), so the plan
    reads only this patient's visits and the same money as their cards. Per currency, never mixed: planned (every
    priced visit of the plan), chargeable (finished priced visits only), paid, left now (of the finished ones) and
    not done yet. Visits awaiting pricing are counted apart, never as money."""
    from apps.finance.services import ZERO

    by_phase = {}
    for v in visits:
        if v.phase_id:
            by_phase.setdefault(v.phase_id, []).append(v)
    phases, money, awaiting, done, linked, step = [], {}, 0, 0, 0, None
    for phase in plan.phases.all():
        mine = sorted(by_phase.get(phase.pk, []), key=lambda v: (v.date or date.max, v.number))
        phases.append({"phase": phase, "visits": mine})
        for v in mine:
            linked += 1
            finished = v.status == Visit.Status.DONE
            done += finished
            m = v.money
            if m["status"] == "awaiting":
                awaiting += 1
            if m["total"] is None:
                continue
            row = money.setdefault(v.amount_currency, {"planned": ZERO, "chargeable": ZERO, "paid": ZERO, "left": ZERO,
                                                       "not_done": ZERO})
            row["planned"] += m["total"]
            row["paid"] += m["paid"]
            if finished:
                row["chargeable"] += m["total"]
                row["left"] += m["remaining"]
            else:
                row["not_done"] += m["total"]
        if step is None and phase.status != phase.Status.COMPLETED:
            open_visit = next((v for v in mine if v.status != Visit.Status.DONE), None)
            step = {"phase": phase, "visit": open_visit,
                    "appointment": open_visit and open_visit.appointments.filter(status="planned").order_by("starts_at").first()}
    return {"plan": plan, "phases": phases, "money": sorted(money.items()), "awaiting": awaiting, "done": done,
            "linked": linked, "completed": sum(p["phase"].status == "completed" for p in phases), "next": step}
