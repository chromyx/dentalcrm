"""Klinika rules: register a patient's visit in one go (patient, treatments, payment, photos, receipt)."""

from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Max
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.core.models import ClinicSettings
from apps.documents.services import store
from apps.finance.models import Payment
from apps.people.models import Person
from apps.people.services import make_patient
from apps.visits.models import Visit
from apps.visits.services import next_number, save_visit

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
def register(*, rows, doctor, date, currency, paid, method, person=None, first_name="", last_name="", phone="",
             photos=(), photo_folder="xray", note=""):
    """Save a finished visit and its receipt. A new patient is created when person is None.
    rows: [{"service": Service or None, "name": str, "teeth": [int], "unit_price": Decimal}]. Returns the Receipt."""
    rows = [r for r in rows if r.get("name") or r.get("service")]
    if not rows:
        raise ValidationError(_("Add at least one treatment."))
    if person is None:
        if not (first_name or last_name):
            raise ValidationError(_("Write the patient's name."))
        person = Person.objects.create(first_name=first_name, last_name=last_name, phone=phone)
        make_patient(person)
    elif not hasattr(person, "patient"):
        make_patient(person)
    visit = Visit(person=person, number=next_number(person), status=Visit.Status.DONE, date=date, currency=currency,
                  doctor=doctor, internal_note=note, is_sample=person.is_sample)
    save_visit(visit, rows)
    paid = paid or Decimal("0")
    if paid < 0:
        raise ValidationError(_("The amount paid cannot be negative."))
    if paid:
        Payment.objects.create(person=person, visit=visit, amount=paid, currency=currency, date=date, method=method,
                               is_sample=person.is_sample)
    for upload in photos:
        store(person, upload, photo_folder, visit=visit, date=date)
    return _new_receipt(visit)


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
