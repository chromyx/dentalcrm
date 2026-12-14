"""Codex's independent check, open points A5–A7 (Klinika v1: lab mail, lab bill, WhatsApp) and A9–A12 (Klinika v2:
doctors' money in instalments, the same payment twice at once, the amount received, local decimals)
(docs/kartela/KONTROLLI.md). Each test failed before its fix."""

from datetime import date
from decimal import Decimal

import pytest
from django.conf import settings
from django.urls import reverse

from apps.clinic import services, whatsapp
from apps.clinic.lab import file_message, find_patient, held
from apps.clinic.models import Doctor, WhatsAppMessage
from apps.documents.models import Document
from apps.finance import lab_bill
from apps.finance.models import ClinicCost, Payment
from apps.finance.services import doctors_money, visit_money
from apps.people.models import Person
from apps.visits.models import VisitItem

from .test_k0_findings import _two_debts, gelda, staff, waiting_visit  # noqa: F401  (fixtures)
from .test_lab import box, mail  # noqa: F401  (fixture)
from .test_whatsapp import checkup, config, sent  # noqa: F401  (fixtures)

pytestmark = pytest.mark.django_db
D = Decimal


def received(doctor, start=None, end=None):
    row = next(r for r in doctors_money(start, end)["rows"] if r["doctor"] == doctor)
    return row["received"].get("ALL", D("0"))


def pay(visit, amount, day, refund=False):
    return Payment.objects.create(person=visit.person, visit=visit, amount=amount, currency="ALL", date=day,
                                  kind=Payment.Kind.REFUND if refund else Payment.Kind.PAYMENT)


def test_a9_instalments_give_the_doctor_the_split_of_the_whole_and_the_taxi_stays_with_the_clinic(gelda):
    visit = waiting_visit(gelda)
    services.price_and_pay(visit, prices={visit.items.get().pk: D("501")}, extras=[{"name": "Taksi", "unit_price": D("501")}])
    pay(visit, D("501"), date(2026, 1, 10))
    pay(visit, D("501"), date(2026, 2, 10))
    assert received(gelda) == D("501")
    assert received(gelda, date(2026, 1, 1), date(2026, 1, 31)) + received(gelda, date(2026, 2, 1), date(2026, 2, 28)) == D("501")
    pay(visit, D("501"), date(2026, 3, 5), refund=True)  # refunds in a later month take back exactly what was given
    pay(visit, D("501"), date(2026, 3, 6), refund=True)
    assert received(gelda) == 0


def test_a9_two_doctors_half_each_get_501_from_two_instalments_of_501(gelda):
    eda = Doctor.objects.get(name="Eda Jemin")
    visit = waiting_visit(gelda)
    VisitItem.objects.create(visit=visit, name="Mbushje", unit_price=None, doctor=eda)
    services.price_and_pay(visit, agreed_total=D("1002"), shares={gelda: D("501"), eda: D("501")})
    pay(visit, D("501"), date(2026, 1, 10))
    pay(visit, D("501"), date(2026, 1, 11))
    assert (received(gelda), received(eda)) == (D("501"), D("501"))


def test_a10_the_same_shared_payment_sent_again_after_a_visit_closed_answers_with_the_first_one(staff, gelda):
    a, b = _two_debts(gelda)
    url = reverse("clinic:pay_debts", args=[a.person.pk])
    data = {"method": "cash", "request_key": "d-9", f"pay_{a.pk}": "7000", f"pay_{b.pk}": "2000"}
    assert staff.post(url, data).status_code == 302
    first = services.pay_visits(a.person, {a: D("7000"), b: D("2000")}, request_key="d-9")  # a is closed now
    assert len(first) == 2 and Payment.objects.count() == 2


def test_a11_an_amount_received_the_lines_do_not_add_up_to_saves_nothing(staff, gelda):
    a, b = _two_debts(gelda)
    url = reverse("clinic:pay_debts", args=[a.person.pk])
    lines = {"method": "cash", f"pay_{a.pk}": "7000", f"pay_{b.pk}": "5000"}
    response = staff.post(url, {**lines, "request_key": "r-1", "received_ALL": "13000"})
    assert response.status_code == 200 and not Payment.objects.exists()
    assert 'value="13000"' in response.content.decode()  # the typed amount stays on the page
    assert staff.post(url, {**lines, "request_key": "r-2", "received_ALL": "12000"}).status_code == 302
    assert Payment.objects.count() == 2


def test_a11_a_line_for_a_visit_another_user_closed_meanwhile_saves_nothing(staff, gelda):
    a, b = _two_debts(gelda)
    services.pay_visits(a.person, {a: D("7000")}, request_key="other-desk")
    response = staff.post(reverse("clinic:pay_debts", args=[a.person.pk]),
                          {"method": "cash", "request_key": "r-3", f"pay_{a.pk}": "7000", f"pay_{b.pk}": "2000"})
    assert response.status_code == 200 and Payment.objects.count() == 1


@pytest.mark.parametrize("language", ["sq", "it"])
def test_a12_amounts_the_page_scripts_read_are_not_written_with_a_decimal_comma(staff, gelda, language):
    visit = waiting_visit(gelda, currency="EUR")
    services.price_and_pay(visit, prices={visit.items.get().pk: D("7.50")})
    staff.cookies[settings.LANGUAGE_COOKIE_NAME] = language
    page = staff.get(reverse("clinic:pay_debts", args=[visit.person.pk])).content.decode()
    price = staff.get(reverse("clinic:price", args=[visit.pk])).content.decode()
    assert f'lang="{language}"' in page and 'data-left="7.50"' in page and 'data-total="7.50"' in price


def test_a5_the_phone_of_one_patient_with_the_name_of_another_is_held_then_filed_by_hand(box, staff):
    Person.objects.create(first_name="Arta", last_name="Skanimi", phone="+355691112233")
    blerta = Person.objects.create(first_name="Blerta", last_name="Kodra")
    record = file_message(mail("Blerta Kodra +355691112233", message_id="<a5@lab>"))
    assert record.person is None and held(record) and not Document.objects.exists()  # never on Arta's file
    assert staff.get(reverse("clinic:lab_file", args=[record.pk])).status_code == 200
    response = staff.post(reverse("clinic:lab_file", args=[record.pk]), {"person": blerta.pk})
    assert response.status_code == 302
    record.refresh_from_db()
    assert record.person == blerta and record.files == 1 and not held(record)
    assert Document.objects.filter(person=blerta).count() == 2  # the PDF and the link
    staff.post(reverse("clinic:lab_file", args=[record.pk]), {"person": blerta.pk})  # pressed twice: once
    assert Document.objects.filter(person=blerta).count() == 2


def test_a5_the_phone_and_name_of_the_same_patient_still_files_it(box):
    arta = Person.objects.create(first_name="Arta", last_name="Skanimi", phone="+355691112233")
    assert file_message(mail("Arta Skanimi +355691112233", message_id="<a5b@lab>")).person == arta
    assert find_patient("Arta Skanimi 12345678901234567") == (arta, False)  # a number that is no phone: no crash


def test_a6_the_same_lab_bill_is_saved_as_costs_once():
    path = lab_bill.keep_pdf(b"%PDF-1.4 same bill")
    rows = [{"date": None, "description": "kurore", "amount": D("4000")}]
    lab_bill.save(rows, "ALL", "Laborator", path, date(2026, 3, 31))
    with pytest.raises(Exception, match="already saved"):
        lab_bill.save(rows, "ALL", "Laborator", lab_bill.keep_pdf(b"%PDF-1.4 same bill"), date(2026, 3, 31))
    assert ClinicCost.objects.count() == 1


def test_a7_a_reminder_is_marked_before_meta_is_asked_so_a_second_run_never_sends_it_again(monkeypatch, config):
    reminder, calls = checkup(), []

    def accepted_then_crash(path, token, payload):
        calls.append(payload)
        assert whatsapp.send_due_reminders() == 0  # a second run at the same moment skips it
        raise RuntimeError("the server stopped after Meta accepted the message")

    monkeypatch.setattr(whatsapp.meta, "post", accepted_then_crash)
    with pytest.raises(RuntimeError):
        whatsapp.send_due_reminders()
    assert whatsapp.send_due_reminders() == 0 and len(calls) == 1  # the next morning: not sent twice
    assert WhatsAppMessage.objects.get(follow_up=reminder).error == whatsapp.SENDING


@pytest.mark.django_db(transaction=True)
def test_a10_the_same_shared_payment_pressed_twice_at_the_same_moment_is_saved_once():
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    from django.db import connections

    doctor = Doctor.objects.create(name="Sample Parallel")
    a, b = _two_debts(doctor)
    ready = Barrier(2, timeout=15)

    def submit():
        try:
            ready.wait()
            return sorted(p.pk for p in services.pay_visits(a.person, {a: D("7000"), b: D("2000")}, request_key="same"))
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        first, second = [pool.submit(submit) for _ in range(2)]
        assert first.result() == second.result()  # the second answer is the first one's payments, no error
    assert Payment.objects.count() == 2 and visit_money(b)["remaining"] == D("3000")
