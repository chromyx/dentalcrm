"""Owner's list of 2026-12-17: the front desk tabs, one press to save a Klinika payment, other costs only for
preventiv patients, the Patients "Not paid" filter, the "your plan changed" window and the clinics page address."""

import re
from decimal import Decimal

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.clinic import services
from apps.clinic.models import Doctor
from apps.core.models import ClinicPackage
from apps.finance.models import Payment
from apps.visits.models import Visit

pytestmark = pytest.mark.django_db


@pytest.fixture
def staff(client, django_user_model):
    client.force_login(django_user_model.objects.create_user("reception", password="x" * 12))
    return client


def awaiting_visit(client):
    person = services.new_patient(first_name="Arta")
    client.post(reverse("clinic:register_for", args=[person.pk]), {
        "doctor": Doctor.objects.get(name="Gelda Lilo").pk, "date": timezone.localdate().isoformat(), "currency": "ALL",
        "photo_folder": "xray", "action": "save", "row_service": [""], "row_name": ["Kurorë"], "row_teeth": ["11"],
        "row_price": [""]})
    return Visit.objects.get(person=person)


def test_one_press_saves_the_payment_and_other_costs_wait_for_a_preventiv(staff):
    visit = awaiting_visit(staff)
    page = staff.get(reverse("clinic:price", args=[visit.pk])).content.decode()
    assert "data-extra" not in page and 'name="final_total"' not in page  # a local patient: no taxi or hotel, no final total
    item = visit.items.get()
    response = staff.post(reverse("clinic:price", args=[visit.pk]), {
        "way": "items", "method": "cash", "action": "pay", f"price_{item.pk}": "5000", "paid": "5000",
        "extra_name": ["Taksi"], "extra_price": ["900"]})
    visit.refresh_from_db()
    assert response.status_code == 302 and response["Location"] == reverse("clinic:receipt", args=[visit.receipt.pk])
    assert Payment.objects.get().amount == Decimal("5000") and visit.total == Decimal("5000")  # no check step, no taxi
    assert not visit.items.filter(is_extra=True).exists()


def test_the_same_amount_again_still_stops_at_the_check(staff):
    visit = awaiting_visit(staff)
    item = visit.items.get()
    data = {"way": "items", "method": "cash", "action": "pay", f"price_{item.pk}": "5000", "paid": "2000"}
    staff.post(reverse("clinic:price", args=[visit.pk]), data)
    again = staff.post(reverse("clinic:price", args=[visit.pk]), {**data, "request_key": "other"})
    assert again.status_code == 200 and 'value="save_payment"' in again.content.decode()  # "a second payment?" asked
    assert Payment.objects.count() == 1


def test_desk_tabs_on_every_desk_page(staff):
    for name in ("clinic:home", "clinic:reception", "clinic:waitlist", "clinic:replies", "clinic:messages",
                 "clinic:doctor_requests"):
        page = staff.get(reverse(name)).content.decode()
        assert 'class="tabs desk-tabs' in page and reverse("clinic:reception") in page, name


def test_patients_not_paid_filter(admin_client):
    owes = services.new_patient(first_name="Owes")
    paid = services.new_patient(first_name="Paid")
    for person, amount in ((owes, "0"), (paid, "3000")):
        services.register(person=person, doctor=Doctor.objects.get(name="Gelda Lilo"), date=timezone.localdate(),
                          currency="ALL", rows=[{"name": "Kurorë", "unit_price": Decimal("3000")}], paid=Decimal(amount),
                          method=Payment.Method.CASH)
    page = admin_client.get(reverse("people:patient_list") + "?show=owes").content.decode()
    assert "Owes" in page and ">Paid<" not in page.replace(" ", "")
    assert re.search(r"ALL 3\D?000", page.split("Owes")[-1])  # what is left, in lek


def test_the_plan_window_shows_once_after_a_new_package(admin_client):
    ClinicPackage.objects.create(plan="pro", config_version=3, announced_version=2)
    assert "pkg-news" in admin_client.get(reverse("clinic:home")).content.decode()
    admin_client.post(reverse("core:package_seen"), {"next": reverse("clinic:home")})
    assert ClinicPackage.objects.get().announced_version == 3
    assert "pkg-news" not in admin_client.get(reverse("clinic:home")).content.decode()
