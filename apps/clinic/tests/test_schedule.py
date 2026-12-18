"""Klinika K4–K5: next appointment, check-up reminders, the doctor's calendar, the Meta vs Klinika balance."""

from datetime import date, datetime, time, timedelta
from decimal import Decimal
from urllib.parse import quote

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.clinic import services
from apps.clinic.models import Chair, Doctor, Receipt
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


def test_next_appointment_takes_a_chair_shown_on_the_calendar(staff, doctor):
    page = reverse("clinic:register_for", args=[services.new_patient(first_name="Besa").pk])
    assert 'name="next_chair"' not in staff.get(page).content.decode()  # no chairs in Settings: no box
    chair = Chair.objects.create(name="Karrigia 2")
    assert 'name="next_chair"' in staff.get(page).content.decode()
    typed, when = in_days(14)
    post(staff, url=page, doctor=doctor.pk, next_at=typed, next_chair=chair.pk)
    assert Appointment.objects.get().chair == chair
    for view in (f"?week={when.date()}", f"?day=1&week={when.date()}"):
        assert "Karrigia 2" in staff.get(reverse("visits:calendar") + view).content.decode()


def test_an_appointment_in_the_past_is_refused_and_nothing_is_saved(staff):
    typed, _when = in_days(-1)
    response = post(staff, next_at=typed)
    assert response.status_code == 200 and not Receipt.objects.exists() and not Visit.objects.exists()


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
    besa = Person.objects.create(first_name="Besa", last_name="Kujtesa", phone="+355681112233")
    add_follow_up(besa, today - timedelta(days=1), reason="Kontroll pas 6 muajsh", rule_key="klinika:1")
    add_follow_up(besa, today, reason="Lead call, not Klinika")
    hidden = Person.objects.create(first_name="Fshehur", last_name="Pronari", owner_only=True)
    add_follow_up(hidden, today, reason="owner only", rule_key="klinika:2")
    page = staff.get(reverse("clinic:home")).content.decode()
    assert "Arta Takimi" in page and "Kurorë" in page and reverse("clinic:register_for", args=[arta.pk]) in page
    assert "Kontroll pas 6 muajsh" in page and "Lead call" not in page and "Pronari" not in page
    assert "https://wa.me/355681112233?text=" + quote("Përshëndetje Besa") in page  # the message is ready in Albanian


def test_pay_the_rest_by_a_date_prints_on_the_receipt_and_leaves_a_reminder(staff, doctor):
    post(staff, doctor=doctor.pk, paid="4000", pay_by="2026-04-10")  # 2 × 5,000 lek, 6,000 still to pay
    receipt = Receipt.objects.get()
    assert receipt.pay_by == date(2026, 4, 10)
    reminder = FollowUp.objects.get(rule_key=f"klinika-pay:{receipt.visit_id}")
    assert reminder.due_on == date(2026, 4, 10) and "6.000" in reminder.reason
    slip = staff.get(reverse("clinic:receipt_80mm", args=[receipt.pk])).content.decode()
    assert "deri më 10/04/2026" in slip and "faturë tatimore" not in slip
    page = staff.get(reverse("clinic:home")).content.decode()  # due long ago, so it is listed
    assert quote("6.000 Lek") in page and "https://wa.me/355691234567?text=" in page


def test_removing_a_visit_removes_its_reminders_and_restoring_brings_them_back(staff, doctor):
    post(staff, doctor=doctor.pk, paid="4000", pay_by="2026-04-10", remind_months="6")
    visit = Receipt.objects.get().visit
    own = add_follow_up(visit.person, date(2026, 4, 11), reason="written by hand")
    file = reverse("people:detail", args=[visit.person_id])
    assert FollowUp.objects.filter(rule_key__startswith="klinika").count() == 2
    assert staff.get(file).context["open_follow_ups"].count() == 3
    url = reverse("visits:archive", args=[visit.pk])
    staff.post(url)
    assert list(FollowUp.objects.all()) == [own]  # the one about the patient stays
    assert list(staff.get(file).context["open_follow_ups"]) == [own]
    staff.post(url, {"restore": "1"})
    assert FollowUp.objects.filter(rule_key__startswith="klinika", status="open").count() == 2


def test_paid_in_full_needs_no_pay_by_date(staff):
    post(staff, paid="10000", pay_by="2026-04-10")
    assert Receipt.objects.get().pay_by is None and not FollowUp.objects.exists()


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


def test_meta_patients_are_on_campaigns_and_patients_like_everyone(admin_client, staff, doctor):
    meta = Person.objects.create(first_name="Marco", last_name="Meta", international=True)  # as a Meta import sets it
    Lead.objects.create(person=meta, external_id="meta:123", campaign_name="Impianti IT")
    staff_page = staff.get(reverse("people:detail", args=[meta.pk]))
    assert staff_page.status_code == 403  # still only a lead: the Admins' work
    services.register(rows=[{"name": "Impianto", "unit_price": D("100")}], doctor=doctor, date=DAY, currency="EUR",
                      paid=D("100"), method="cash", person=meta)
    Lead.objects.filter(person=meta).update(converted_at=timezone.now())
    assert staff.get(reverse("people:detail", args=[meta.pk])).status_code == 200  # a patient now, for everyone
    page = admin_client.get(reverse("marketing:campaigns") + "?period=all").content.decode()
    assert "Patients from Meta" in page and "Marco Meta" in page and "Impianti IT" in page
    page = admin_client.get(reverse("finance:overview") + "?period=all").content.decode()
    assert "Meta patients" not in page


def test_calendar_shows_check_ups_that_fall_due(staff, doctor):
    other = Doctor.objects.create(name="Dr. Tjetri")
    for name, who in (("Besa Kontrolli", doctor), ("Drita Tjeter", other)):
        person = Person.objects.create(first_name=name)
        visit = Visit.objects.create(person=person, number=1, status=Visit.Status.DONE, date=DAY, doctor=who)
        add_follow_up(person, DAY + timedelta(days=1), reason="Kontroll pas 6 muajsh", rule_key=f"klinika:{visit.pk}")
    url = reverse("visits:calendar") + "?week=" + DAY.isoformat()
    everyone = staff.get(url).content.decode()
    assert "Besa Kontrolli" in everyone and "Drita Tjeter" in everyone and "Kontroll pas 6 muajsh" in everyone
    gelda = staff.get(url + f"&doctor={doctor.pk}").content.decode()
    assert "Besa Kontrolli" in gelda and "Drita Tjeter" not in gelda


def test_klinika_row_says_which_doctor_did_it(staff, doctor):
    other = Doctor.objects.get(name="Eda Jemin")
    person = services.new_patient(first_name="Besa")
    assert 'name="row_doctor"' in staff.get(reverse("clinic:register_for", args=[person.pk])).content.decode()
    post(staff, row_service=["", ""], row_name=["Heqje", "Mbushje"], row_teeth=["", ""], row_qty=["4", "4"],
         row_price=["2000", "3000"], row_doctor=["", str(other.pk)])
    items = {i.name: i for i in Receipt.objects.get().visit.items.all()}
    assert items["Heqje"].doctor is None and items["Heqje"].done_by == doctor
    assert items["Mbushje"].doctor == other and items["Mbushje"].done_by == other
