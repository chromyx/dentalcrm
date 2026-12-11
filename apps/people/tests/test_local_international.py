"""Local and international patients (owner, 2026-12-11): Staff only ever see local patients; local patients never
"arrive"; Klinika quantity, local lek prices, the doctor and "Save and exit"."""

from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.catalogue.models import Service
from apps.clinic.models import Doctor, Receipt
from apps.core.models import ExchangeRate
from apps.people.models import Lead, Person
from apps.people.services import make_patient, refresh_journey
from apps.visits.models import Visit
from apps.visits.services import calendar_week, save_visit

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def staff(client, django_user_model):
    client.force_login(django_user_model.objects.create_user("reception", password="x" * 12))
    return client


@pytest.fixture
def admin(client, django_user_model):
    client.force_login(django_user_model.objects.create_user("coordinator", password="x" * 12, is_staff=True))
    return client


@pytest.fixture
def people():
    local = Person.objects.create(first_name="Gledis", last_name="Local", phone="+355691234567")
    italian = Person.objects.create(first_name="Marco", last_name="Rossi", phone="+393451234567", international=True)
    for p in (local, italian):
        make_patient(p)
    return local, italian


def test_staff_never_see_international_patients(staff, people):
    local, italian = people
    assert staff.get(reverse("people:detail", args=[local.pk])).status_code == 200
    page = staff.get(reverse("people:detail", args=[italian.pk]))
    assert page.status_code == 403 and "Ask an administrator" in page.content.decode()  # never a bare "not found"
    assert staff.get(reverse("people:edit", args=[italian.pk])).status_code == 403
    visit = Visit.objects.create(person=italian, number=1, currency="EUR")
    assert staff.get(reverse("visits:edit", args=[visit.pk])).status_code == 403  # opened by its own number too
    listed = staff.get(reverse("people:patient_list")).content.decode()
    assert "Gledis" in listed and "Rossi" not in listed
    found = staff.get(reverse("people:search"), {"q": "Rossi"}).content.decode()
    assert reverse("people:detail", args=[italian.pk]) not in found


def test_staff_menu_and_pages_are_klinika_patients_preventivi_calendar(staff, people):
    assert staff.get(reverse("core:home"))["Location"] == reverse("clinic:home")  # no Today for Staff
    for name in ("people:lead_list", "people:lead_board", "finance:overview", "marketing:campaigns"):
        assert staff.get(reverse(name)).status_code == 403, name
    page = staff.get(reverse("clinic:home")).content.decode()
    assert reverse("people:lead_board") not in page and reverse("finance:overview") not in page
    assert reverse("people:patient_list") in page and reverse("visits:calendar") in page


def test_admin_sees_everyone_and_filters_local_or_international(admin, people):
    local, italian = people
    assert admin.get(reverse("people:detail", args=[italian.pk])).status_code == 200
    only = admin.get(reverse("people:patient_list"), {"where": "international"}).content.decode()
    assert "Rossi" in only and "Gledis" not in only


def test_staff_cannot_make_anyone_international(staff, people):
    local, _italian = people
    staff.post(reverse("people:edit", args=[local.pk]), {"first_name": "Gledis", "last_name": "Local",
                                                         "phone": local.phone, "preferred_language": "it",
                                                         "international": "on"})
    local.refresh_from_db()
    assert local.international is False


def test_a_hand_made_lead_is_international_unless_unticked(admin):
    admin.post(reverse("people:lead_create"), {"name": "Anna Bianchi", "received_at": "2026-12-01T10:00", "international": "on"})
    admin.post(reverse("people:lead_create"), {"name": "Besa Krasniqi", "received_at": "2026-12-01T10:00"})
    assert Person.objects.get(last_name="Bianchi").international and not Person.objects.get(last_name="Krasniqi").international


def test_a_local_patient_with_a_visit_today_never_arrives(people):
    """Gledis (2026-12-11): a local patient's booked visit showed as "arrives today" because it had no doctor."""
    local, italian = people
    today = timezone.localdate()
    for p in (local, italian):
        Visit.objects.create(person=p, number=1, status=Visit.Status.BOOKED, date=today, currency="ALL")
    monday = today - timedelta(days=today.weekday())
    day = next(d for d in calendar_week(monday) if d["date"] == today)
    assert [i["obj"].person for i in day["items"] if i["kind"] == "arrives"] == [italian]
    local_day = next(d for d in calendar_week(monday, local_only=True) if d["date"] == today)
    assert [v.person for v in local_day["visits"]] == [local]  # Staff's calendar: local patients only
    assert refresh_journey(local) == "in_treatment" and refresh_journey(italian) == "arrived"


def test_klinika_quantity_without_teeth_and_save_and_exit(staff):
    doctor = Doctor.objects.get(name="Gelda Lilo")
    data = {"doctor": doctor.pk, "first_name": "Arta", "date": "2026-03-10", "currency": "ALL", "paid": "", "method": "cash",
            "photo_folder": "xray", "row_service": [""], "row_name": ["Mbushje"], "row_teeth": [""], "row_qty": ["8"],
            "row_price": ["4000"], "exit": "1"}
    response = staff.post(reverse("clinic:register"), data)
    assert response["Location"] == reverse("clinic:home")  # "Ruaj dhe dil": no receipt page
    item = Receipt.objects.get().visit.items.get()
    assert (item.quantity, item.unit_price, item.amount) == (8, D("4000"), D("32000"))
    page = staff.post(reverse("clinic:register"), {**data, "row_qty": ["0"]}).content.decode()
    assert "the quantity must be a whole number" in page and Receipt.objects.count() == 1


def test_klinika_needs_the_doctor(staff):
    data = {"first_name": "Arta", "date": "2026-03-10", "currency": "ALL", "method": "cash", "photo_folder": "xray",
            "row_service": [""], "row_name": ["Mbushje"], "row_teeth": ["16"], "row_price": ["4000"]}
    page = staff.post(reverse("clinic:register"), data).content.decode()
    assert "Choose the doctor." in page and not Receipt.objects.exists()


def test_local_patients_pay_the_lek_price_list(staff, people):
    local, italian = people
    ExchangeRate.objects.create(all_per_eur=D("100"))
    filling = Service.objects.create(name_en="Filling", price=D("60"), price_lek=D("4000"))
    rows = lambda: [{"service": filling, "teeth": [16]}]  # no price typed: the price list decides
    local_visit = save_visit(Visit(person=local, number=1, currency="ALL"), rows())
    italian_visit = save_visit(Visit(person=italian, number=1, currency="ALL"), rows())
    assert local_visit.items.get().unit_price == D("4000")
    assert italian_visit.items.get().unit_price == D("6000")  # 60 € at the day's rate
    page = staff.get(reverse("clinic:prices")).content.decode()
    assert "4.000" in page and "Filling" in page and "60,00" not in page  # Staff see lek prices only


def test_klinika_warns_when_the_exchange_rate_stopped_updating(staff):
    ExchangeRate.objects.create(all_per_eur=D("100"), effective_from=timezone.now() - timedelta(days=30))
    assert "was last updated on" in staff.get(reverse("clinic:home")).content.decode()


def test_meta_leads_are_international(monkeypatch):
    from apps.marketing.services import import_lead

    lead, _created = import_lead({"id": "777", "created_time": "2026-12-01T10:00:00+0000", "field_data": [
        {"name": "full_name", "values": ["Giulia Verdi"]}, {"name": "phone_number", "values": ["+39 345 999 0000"]}]})
    assert lead.person.international and Lead.objects.get(external_id="meta:777")
