"""B2 (2026-12-19): import with opening balances. Opening debt and credit per currency show in the patient's balance,
the same sheet twice changes nothing, and they never count as this period's work, money received or doctors' pay.
The check screen says what Import will do with each row and why. Fictional people only."""

from decimal import Decimal

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from django.utils import timezone

from apps.clinic.models import Doctor
from apps.core.models import ExchangeRate
from apps.finance import agreements, ledger, services
from apps.finance.models import DoctorAgreement, Payment
from apps.finance.tests.test_f2b import turn_on
from apps.people.importer import BALANCE
from apps.people.models import Person
from apps.visits.models import Visit, VisitItem

pytestmark = pytest.mark.django_db
D = Decimal
URL = "people:patient_import"
SHEET = ("emri;mbiemri;telefoni;datëlindja;detyrim lek;detyrim euro;paradhënie lek;paradhënie euro\n"
         "Arta;Sintetike;0691110001;01.02.1980;12000;300;;50\n"
         "Besa;Sintetike;0691110002;;;;2500;\n"
         "Cen;Sintetik;0691110003;;12000,50;;;\n"  # lek with decimals
         "Dita;Sintetike;0691110004;;-5;;;\n")  # a minus in a debt column


@pytest.fixture
def owner(client, django_user_model):
    ExchangeRate.objects.create(all_per_eur=D("100"))
    client.force_login(django_user_model.objects.create_superuser("owner", password="x" * 12))
    return client


def send(owner, text, apply=True):
    data = {"file": SimpleUploadedFile("l.csv", text.encode())} | ({"apply": "1"} if apply else {})
    return owner.post(reverse(URL), data)


def test_the_check_screen_says_what_each_row_will_do_and_saves_nothing(owner):
    plan = send(owner, SHEET, apply=False).context["plan"]
    assert [(p["name"], p["action"]) for p in plan] == [
        ("Arta Sintetike", "create"), ("Besa Sintetike", "create"), ("Cen Sintetik", "skip"), ("Dita Sintetike", "skip")]
    assert "whole numbers" in plan[2]["why"] and "0 or more" in plan[3]["why"]
    assert [(str(o["kind"]), o["amount"], o["currency"]) for o in plan[0]["opening"]] == [
        ("Opening credit", D(50), "EUR"), ("Opening debt", D(12000), "ALL"), ("Opening debt", D(300), "EUR")]
    assert not Person.objects.exists() and not Payment.objects.exists()


def test_opening_debt_and_credit_per_currency_and_the_same_sheet_twice_changes_nothing(owner):
    for _ in range(2):
        send(owner, SHEET)
    arta, besa = Person.objects.get(first_name="Arta"), Person.objects.get(first_name="Besa")
    rows = ledger.balances(arta)
    assert (rows["ALL"]["remaining"], rows["EUR"]["remaining"], rows["EUR"]["credit"]) == (D(12000), D(300), D(50))
    assert ledger.credit(besa) == {"ALL": D(2500)} and ledger.owed(arta) == {"ALL": D(12000), "EUR": D(250)}
    assert ledger.owing([arta.pk, besa.pk]) == {arta.pk: {"ALL": D(12000), "EUR": D(300)}}
    assert Visit.objects.count() == 2 and Payment.objects.count() == 2
    again = send(owner, SHEET, apply=False).context["plan"]
    assert [p["action"] for p in again[:2]] == ["skip", "skip"] and "imported before" in again[0]["why"]

    # another list for the same patient (same name and date of birth): fills in, never a second opening debt
    other = "emri;mbiemri;datëlindja;adresa;detyrim lek\nArta;Sintetike;01.02.1980;Tiranë;9000\n"
    plan = send(owner, other, apply=False).context["plan"]
    assert plan[0]["action"] == "enrich" and plan[0]["opening"][0]["there"]
    send(owner, other)
    arta.refresh_from_db()
    assert arta.address == "Tiranë" and ledger.balances(arta)["ALL"]["remaining"] == D(12000)

    page = owner.get(reverse("people:detail", args=[arta.pk]) + "?tab=visits")
    assert page.status_code == 200 and BALANCE in page.content.decode()
    money = owner.get(reverse("people:detail", args=[arta.pk]) + "?tab=money")
    assert money.status_code == 200 and "Credit from the previous program" in money.content.decode()


def test_opening_balances_are_never_work_money_received_or_doctors_pay(owner):
    turn_on()
    gama = Doctor.objects.create(name="Gama Sintetik")
    DoctorAgreement.objects.create(doctor=gama, valid_from=timezone.localdate().replace(day=1), method="work")
    send(owner, SHEET)
    arta, besa = Person.objects.get(first_name="Arta"), Person.objects.get(first_name="Besa")
    today = timezone.localdate()
    assert ledger.received(Payment.objects.all()) == {} and not services.paid_in(None, None).exists()
    assert ledger.day_totals(today) == {}
    overview = services.clinic_overview("all")
    assert overview["received_by"] == {} and overview["outstanding"] == {"ALL": D(12000), "EUR": D(250)}
    opening = Visit.objects.get(person=arta, currency="ALL")
    assert (opening.date, opening.done_at, opening.doctor) == (None, None, None)  # no day's work, no calendar, no doctor

    # paying the old debt later is money received that day, still nobody's work or pay
    ledger.post(arta, D(5000), "ALL", visit=opening, date=today)
    assert ledger.received(Payment.objects.all()) == {"ALL": D(5000)}
    assert all(not r["received"] for r in services.doctors_money()["rows"])
    assert agreements.preview(today.replace(day=1), today)["rows"] == []

    # the credit pays a new visit: not money received again, and the doctor's work counts as usual
    visit = Visit.objects.create(person=besa, status=Visit.Status.DONE, date=today, currency="ALL", doctor=gama)
    VisitItem.objects.create(visit=visit, name="Mbushje", unit_price=D(4000))
    ledger.use_credit(besa, visit)
    assert ledger.credit(besa) == {} and ledger.balances(besa)["ALL"]["remaining"] == D(1500)
    assert ledger.received(Payment.objects.all()) == {"ALL": D(5000)}
