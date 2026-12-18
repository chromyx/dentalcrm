"""Klinika v2 steps 2–3 (docs/PLAN_KLINIKA_V2.md): a patient with the name only, a visit saved without prices and
without a payment or receipt, "Calculate the total" later (a price per treatment or one agreed total), other costs,
free, partial payments, and a confirmed total that only an administrator changes."""

from datetime import date
from decimal import Decimal

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.clinic import services
from apps.clinic.models import Doctor, Receipt
from apps.finance.models import Payment
from apps.finance.services import visit_money, work_split
from apps.finance.tests.payment_page import klinika_check_and_save
from apps.people.models import PatientProfile, Person
from apps.visits.models import Visit, VisitDoctorShare

pytestmark = pytest.mark.django_db
D = Decimal
DAY = date(2026, 3, 10)


@pytest.fixture
def staff(client, django_user_model):
    client.force_login(django_user_model.objects.create_user("reception", password="x" * 12))
    return client


@pytest.fixture
def gelda():
    return Doctor.objects.get(name="Gelda Lilo")


def new_visit(client, gelda, action="save", **rows):
    person = services.new_patient(first_name="Arta")
    data = {"doctor": gelda.pk, "date": DAY.isoformat(), "currency": "ALL", "photo_folder": "xray", "action": action,
            "row_service": [""], "row_name": ["Kurorë"], "row_teeth": ["11 21"], "row_price": [""], **rows}
    return client.post(reverse("clinic:register_for", args=[person.pk]), data)


def price(client, visit, **data):
    return klinika_check_and_save(client, reverse("clinic:price", args=[visit.pk]),
                                  {"way": "items", "method": "cash", "action": "pay", **data})


def test_a_patient_with_the_name_only(staff):
    response = staff.post(reverse("clinic:register"), {"first_name": "Arta", "action": "save"})
    person = Person.objects.get()
    assert response["Location"] == reverse("people:detail", args=[person.pk])
    assert (person.first_name, person.last_name, person.phone) == ("Arta", "", "")
    assert PatientProfile.objects.filter(person=person).exists()
    response = staff.post(reverse("clinic:register"), {"first_name": "Besa", "action": "visit"})
    assert response["Location"] == reverse("clinic:register_for", args=[Person.objects.get(first_name="Besa").pk])



def test_a_web_address_is_never_saved_as_a_name(staff):
    """2026-12-17 a page address was pasted into both name boxes and showed as a patient on Klinika."""
    url = "https://dentalcrm.example/klinika/new/2898/"
    response = staff.post(reverse("clinic:register"), {"first_name": url, "last_name": url, "action": "save"})
    assert response.status_code == 200 and not Person.objects.exists()
    assert "web address" in response.content.decode()
    from apps.people.forms import no_link

    assert no_link("Arta") == "Arta"

def test_a_visit_without_prices_is_saved_with_no_payment_or_receipt(staff, gelda):
    response = new_visit(staff, gelda)
    visit = Visit.objects.get()
    assert response.status_code == 302 and visit.pricing == Visit.Pricing.AWAITING
    assert visit.items.get().unit_price is None and not Receipt.objects.exists() and not Payment.objects.exists()
    assert visit_money(visit)["status"] == "awaiting"
    assert "Kurorë" in staff.get(reverse("clinic:home")).content.decode()  # listed under Awaiting pricing


def test_every_price_typed_confirms_the_total_at_once(staff, gelda):
    response = new_visit(staff, gelda, row_price=["20000"])
    receipt = Receipt.objects.get()
    assert response["Location"] == reverse("clinic:receipt", args=[receipt.pk])
    assert receipt.visit.pricing == Visit.Pricing.CONFIRMED and receipt.visit.total == D("40000")
    assert visit_money(receipt.visit)["status"] == "unpaid"


def test_pricing_later_with_other_costs_and_a_partial_payment(staff, gelda):
    from apps.quotations.models import Quotation

    new_visit(staff, gelda)
    visit = Visit.objects.get()
    Quotation.objects.create(person=visit.person, reference="T-1")  # other costs: preventiv patients only (2026-12-17)
    item = visit.items.get()
    response = price(staff, visit, **{f"price_{item.pk}": "19000"}, extra_name=["Taksi"], extra_price=["2000"],
                     paid="10000", pay_by="2026-03-20")
    receipt = Receipt.objects.get()
    assert response["Location"] == reverse("clinic:receipt", args=[receipt.pk])
    visit.refresh_from_db()
    assert (visit.subtotal, visit.discount, visit.total) == (D("40000"), D("0"), D("40000"))
    assert visit_money(visit) == {"status": "partial", "total": D("40000"), "paid": D("10000"), "remaining": D("30000")}
    assert receipt.pay_by == date(2026, 3, 20) and Payment.objects.get().date == timezone.localdate()  # paid today, worked on DAY (A1)
    # the rest, later: staff take a payment, the confirmed total stays as it is
    response = price(staff, visit, **{f"price_{item.pk}": "1"}, paid="30000")
    visit.refresh_from_db()
    assert visit.total == D("40000") and visit_money(visit)["status"] == "paid" and Receipt.objects.count() == 1


def test_one_agreed_total_for_the_visit_prints_as_one_line(staff, gelda):
    new_visit(staff, gelda, row_name=["Kurorë", "Pastrim"], row_teeth=["11 21", ""], row_price=["", ""],
              row_service=["", ""])
    visit = Visit.objects.get()
    price(staff, visit, way="agreed", agreed_total="45000", paid="45000")
    visit.refresh_from_db()
    assert (visit.agreed_total, visit.total) == (D("45000"), D("45000")) and visit_money(visit)["status"] == "paid"
    page = staff.get(reverse("clinic:receipt", args=[visit.receipt.pk])).content.decode()
    assert "Kurorë + Pastrim" in page and "45.000" in page
    assert work_split(visit) == {gelda: D(1)}


def test_an_agreed_total_with_two_doctors_needs_each_ones_part(staff, gelda):
    eda = Doctor.objects.get(name="Eda Jemin")
    new_visit(staff, gelda, row_name=["Heqje", "Mbushje"], row_teeth=["", ""], row_price=["", ""],
              row_service=["", ""], row_doctor=["", str(eda.pk)])
    visit = Visit.objects.get()
    response = price(staff, visit, way="agreed", agreed_total="30000")
    assert response.status_code == 200 and "must add up" in response.content.decode() and not Receipt.objects.exists()
    price(staff, visit, way="agreed", agreed_total="30000", **{f"share_{gelda.pk}": "20000", f"share_{eda.pk}": "10000"})
    assert {(s.doctor, s.amount) for s in VisitDoctorShare.objects.all()} == {(gelda, D("20000")), (eda, D("10000"))}


def test_free_is_chosen_and_asks_nothing(staff, gelda):
    new_visit(staff, gelda)
    visit = Visit.objects.get()
    price(staff, visit, free="on")
    visit.refresh_from_db()
    assert visit.pricing == Visit.Pricing.FREE and visit_money(visit)["status"] == "free" and Receipt.objects.exists()


@pytest.mark.parametrize("data, message", [
    ({}, "Write a price for every treatment"),
    ({"way": "agreed", "agreed_total": "4999.50"}, "whole numbers"),
    ({"way": "agreed", "agreed_total": "5000", "paid": "6000"}, "more than what is left"),
])
def test_wrong_amounts_confirm_nothing(staff, gelda, data, message):
    new_visit(staff, gelda)
    visit = Visit.objects.get()
    response = price(staff, visit, **data)
    visit.refresh_from_db()
    assert message in response.content.decode() and visit.pricing == Visit.Pricing.AWAITING
    assert not Receipt.objects.exists() and not Payment.objects.exists()


def test_only_an_administrator_changes_a_confirmed_total(staff, client, gelda, django_user_model):
    new_visit(staff, gelda, row_price=["20000"])
    visit = Visit.objects.get()
    item = visit.items.get()
    assert "Only an administrator can change it" in staff.get(reverse("clinic:price", args=[visit.pk])).content.decode()
    admin = django_user_model.objects.create_user("admin", password="x" * 12, is_staff=True)
    client.force_login(admin)
    price(client, visit, **{f"price_{item.pk}": "15000"})
    visit.refresh_from_db()
    assert visit.total == D("30000")


def test_a_price_and_payment_with_a_thousands_dot(staff, gelda):
    new_visit(staff, gelda, row_price=["10.000"])  # 2 teeth
    visit = Visit.objects.get()
    assert visit.items.get().unit_price == D("10000")
    price(staff, visit, paid="5.000")
    assert Payment.objects.get().amount == D("5000")


def test_an_administrator_taking_a_payment_keeps_the_discount(staff, client, gelda, django_user_model):
    new_visit(staff, gelda, row_price=["2750"])  # 2 teeth: 5 500
    visit = Visit.objects.get()
    visit.discount = D("501")
    visit.save()
    client.force_login(django_user_model.objects.create_user("admin", password="x" * 12, is_staff=True))
    price(client, visit, paid="1000")
    visit.refresh_from_db()
    assert (visit.discount, visit.total, visit_money(visit)["remaining"]) == (D("501"), D("4999"), D("3999"))


def test_the_patient_file_shows_each_visit_s_money_newest_first_and_currencies_apart(staff, gelda):
    new_visit(staff, gelda, row_price=["20000"])  # 40.000 Lek, confirmed
    person = Person.objects.get()
    staff.post(reverse("clinic:register_for", args=[person.pk]), {
        "doctor": gelda.pk, "date": "2026-03-12", "currency": "EUR", "photo_folder": "xray", "action": "save",
        "row_service": [""], "row_name": ["Pastrim"], "row_teeth": [""], "row_price": [""]})  # waits for its price
    page = staff.get(reverse("people:detail", args=[person.pk]), {"tab": "visits"}).content.decode()
    assert "1 visit awaiting pricing" in page and "40.000" in page and "Unpaid" in page
    assert page.index("Pastrim") < page.index("Kurorë")  # newest first
    assert reverse("clinic:price", args=[Visit.objects.get(currency="EUR").pk]) in page
    assert "EUR" not in page.split('class="card v-summary"')[1].split("</div>\n</div>")[0].split("awaiting")[0]  # euro waits: no euro money yet
