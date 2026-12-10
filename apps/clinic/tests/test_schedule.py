"""Klinika K4–K5: next appointment, check-up reminders, the doctor's calendar, the Meta vs Klinika balance."""

from datetime import date, datetime, time, timedelta
from decimal import Decimal

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.clinic import services
from apps.clinic.models import Doctor, Receipt
from apps.finance.models import Payment
from apps.finance.services import clinic_overview
from apps.marketing.models import AdSpend
from apps.people.models import FollowUp, Lead, Person
from apps.people.services import add_follow_up
from apps.visits.models import Appointment, Visit

from .test_clinic import DAY, doctor, post, staff  # noqa: F401  (fixtures)

pytestmark = pytest.mark.django_db
D = Decimal


def in_days(days, hour=10):
    """A local time `days` from now at `hour`:00, as the page's date-time box sends it, and as an aware datetime."""
    when = timezone.localtime(timezone.now() + timedelta(days=days)).replace(hour=hour, minute=0, second=0, microsecond=0)
    return when.strftime("%Y-%m-%dT%H:%M"), when


def at(day, hour=10):
    return timezone.make_aware(datetime.combine(day, time(hour)))


def test_next_appointment_books_a_visit_with_the_doctor_and_prints_on_the_receipt(staff, doctor):
    typed, when = in_days(14)
    post(staff, doctor=doctor.pk, next_at=typed, next_what="Kontroll")
    receipt = Receipt.objects.get()
    following = Visit.objects.exclude(pk=receipt.visit_id).get()
    assert (following.person, following.status, following.doctor, following.number) == (
        receipt.visit.person, Visit.Status.BOOKED, doctor, 2)
    appointment = following.appointments.get()
    assert (appointment.starts_at, appointment.what, following.date) == (when, "Kontroll", when.date())
    slip = staff.get(reverse("clinic:receipt_80mm", args=[receipt.pk])).content.decode()
    assert "Takimi i radhës" in slip and when.strftime("%d/%m/%Y 10:00") in slip


def test_an_appointment_in_the_past_is_refused_and_nothing_is_saved(staff):
    typed, _when = in_days(-1)
    response = post(staff, next_at=typed)
    assert response.status_code == 200 and not Receipt.objects.exists() and not Person.objects.exists()


def test_check_up_reminder_is_due_months_later(staff):
    post(staff, remind_months="6")
    visit = Receipt.objects.get().visit
    reminder = FollowUp.objects.get()
    assert (reminder.person, reminder.due_on, reminder.rule_key) == (visit.person, date(2026, 9, 10), f"klinika:{visit.pk}")
    assert "6" in reminder.reason


@pytest.mark.parametrize("day, months, expected", [
    (date(2026, 3, 10), 3, date(2026, 6, 10)),
    (date(2026, 11, 15), 3, date(2027, 2, 15)),     # over the new year
    (date(2026, 8, 31), 6, date(2027, 2, 28)),      # February has no 31st
    (date(2027, 8, 31), 6, date(2028, 2, 29)),      # leap year
    (date(2026, 1, 31), 12, date(2027, 1, 31)),
])
def test_months_later(day, months, expected):
    assert services.months_later(day, months) == expected


def test_coming_back_for_the_booked_appointment_fills_in_that_visit(staff, doctor):
    typed, when = in_days(3)
    post(staff, doctor=doctor.pk, next_at=typed)
    person = Person.objects.get()
    booked = Visit.objects.get(status=Visit.Status.BOOKED)
    post(staff, url=reverse("clinic:register_for", args=[person.pk]), date=when.date().isoformat(),
         row_name=["Kontroll"], row_teeth=[""], row_price=["1000"])
    assert Visit.objects.count() == 2  # no third visit: the booked one was done
    booked.refresh_from_db()
    assert booked.status == Visit.Status.DONE and booked.items.get().name == "Kontroll" and booked.receipt
    assert booked.appointments.get().status == Appointment.Status.DONE


def test_klinika_page_lists_todays_appointments_and_due_reminders(staff, doctor):
    today = timezone.localdate()
    arta = Person.objects.create(first_name="Arta", last_name="Takimi")
    visit = Visit.objects.create(person=arta, number=1, status=Visit.Status.BOOKED, date=today, doctor=doctor)
    Appointment.objects.create(visit=visit, starts_at=at(today), what="Kurorë")
    besa = Person.objects.create(first_name="Besa", last_name="Kujtesa")
    add_follow_up(besa, today - timedelta(days=1), reason="Kontroll pas 6 muajsh", rule_key="klinika:1")
    add_follow_up(besa, today, reason="Lead call, not Klinika")
    hidden = Person.objects.create(first_name="Fshehur", last_name="Pronari", owner_only=True)
    add_follow_up(hidden, today, reason="owner only", rule_key="klinika:2")
    page = staff.get(reverse("clinic:home")).content.decode()
    assert "Arta Takimi" in page and "Kurorë" in page and reverse("clinic:register_for", args=[arta.pk]) in page
    assert "Kontroll pas 6 muajsh" in page and "Lead call" not in page and "Pronari" not in page


def test_calendar_shows_one_doctors_schedule(staff, doctor):
    other = Doctor.objects.create(name="Dr. Tjetri")
    for name, who in (("Gelda Patient", doctor), ("Other Patient", other)):
        visit = Visit.objects.create(person=Person.objects.create(first_name=name), number=1, status=Visit.Status.PROJECTED,
                                     doctor=who)
        Appointment.objects.create(visit=visit, starts_at=at(DAY))
    url = reverse("visits:calendar") + "?week=" + DAY.isoformat()
    everyone = staff.get(url).content.decode()
    assert "Gelda Patient" in everyone and "Other Patient" in everyone
    assert "arrives today" not in everyone  # local Klinika patients do not fly in
    gelda = staff.get(url + f"&doctor={doctor.pk}").content.decode()
    assert "Gelda Patient" in gelda and "Other Patient" not in gelda


def test_finances_balance_meta_vs_klinika(admin_client, doctor):
    meta = Person.objects.create(first_name="Marco", last_name="Meta")
    Lead.objects.create(person=meta, external_id="meta:123")
    services.register(rows=[{"name": "Impianto", "unit_price": D("100")}], doctor=doctor, date=DAY, currency="EUR",
                      paid=D("100"), method="cash", person=meta)  # a Meta patient seen in Klinika stays Meta
    services.register(rows=[{"name": "Mbushje", "unit_price": D("50")}], doctor=doctor, date=DAY, currency="EUR",
                      paid=D("50"), method="cash", first_name="Arta")
    Payment.objects.create(person=Person.objects.create(first_name="Referred"), amount=D("30"), currency="EUR", date=DAY,
                           method="cash")
    AdSpend.objects.create(campaign_name="Test campaign", date=DAY, spend=D("40"), spend_eur=D("40"))
    balance = {g["key"]: g for g in clinic_overview("all")["balance"]}
    assert (balance["meta"]["people"], balance["meta"]["received"], balance["meta"]["costs"], balance["meta"]["net"]) == (
        1, D("100"), D("40"), D("60"))
    assert (balance["klinika"]["people"], balance["klinika"]["received"], balance["klinika"]["costs"]) == (1, D("50"), D("0"))
    assert (balance["other"]["people"], balance["other"]["received"]) == (1, D("30"))
    page = admin_client.get(reverse("finance:overview") + "?period=all").content.decode()
    assert "Meta patients" in page and "Klinika patients" in page
