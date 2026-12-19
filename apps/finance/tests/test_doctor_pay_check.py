"""Seat 2's independent check of doctor pay (DOCTOR_PAY.md, agreements.py), 2026-12-19. A case of its own, worked out
by hand first, then compared with agreements.period_pay and Finances → Doctors. Fictional people and amounts only.

Terms from 01.01.2026: Drita = own work minus its costs, released with each payment; Erion = the same, released when
the visit is fully paid; Fatos = a wage of 50,000 lek a month (his own work earns nothing more). 100 lek = 1 euro.
Patient Besa; her first visit is Drita's, so Drita is her own doctor (it changes nothing for these two methods).

V1, lek, 05.06: filling 6,000 (Drita) + cleaning 3,000 (Erion) = 9,000; lab 1,500 lek names Erion.
    paid 4,500 on 05.06, 4,500 on 03.07; service refund 900 on 20.07 (10 % of the visit back).
V2, euro, 20.06: crown 500 (Erion) + consultation 100 (Fatos) = 600; lab 100 € names Erion.
    paid 240 on 20.06, 360 on 10.07.

By hand (work = the doctor's part of what was paid; costs follow what is paid of the price that day, so a refund
never shrinks them: owner, 2026-12-19):
June  V1 half paid:  Drita work 3,000, pay 3,000 | Erion work 1,500, pay 0 (1,500 held, 4,500 left)
      V2 40 % paid:  Erion work 200 €, pay 0 (400 € held, 360 € left) | Fatos work 40 €, pay 0
      wage:          Fatos 50,000 lek
July  V1 paid, then 10 % back (fraction 0.9):  Drita work +3,000 −600 = 2,400, pay 2,400
                     Erion work +1,500 −300 = 1,200, costs 1,500, pay 2,700 − 1,500 = 1,200
      V2 paid:       Erion work +300 €, costs 100 €, pay 400 € | Fatos work +60 €, pay 0
      wage:          Fatos 50,000 lek
Totals: Drita 5,400 lek (6,000 × 0.9), Erion 1,200 lek (3,000 × 0.9 − 1,500) and 400 € (500 − 100), Fatos 100,000 lek.

June closed (cash 4,500 lek and 240 €), then a lab bill of 600 lek dated 06.06 naming Drita arrives on V1. The records
now give Drita (6,000 − 600) × 0.5 = 2,700 for June: June keeps 3,000 and lists −300; by the end of July the records
give 6,000 × 0.9 − 600 = 4,800, so July is 4,800 − 2,700 = 2,100, minus the 300 carried = 1,800. June + July = 4,800."""

from datetime import date
from decimal import Decimal

import pytest
from django.urls import reverse

from apps.clinic.models import Doctor
from apps.finance import agreements, ledger
from apps.finance.models import DoctorAgreement, Expense
from apps.finance.tests.test_f2b import turn_on
from apps.finance.tests.test_ledger import arta  # noqa: F401  (fixture: a patient, 100 lek = 1 euro)
from apps.visits.models import Visit, VisitItem

pytestmark = pytest.mark.django_db
D = Decimal
JUN, JUL = (date(2026, 6, 1), date(2026, 6, 30)), (date(2026, 7, 1), date(2026, 7, 31))


def case(patient):
    turn_on()
    drita, erion, fatos = (Doctor.objects.create(name=n) for n in ("Drita Sintetike", "Erion Sintetik", "Fatos Sintetik"))
    start = date(2026, 1, 1)
    DoctorAgreement.objects.create(doctor=drita, valid_from=start, method="work", release="proportional")
    DoctorAgreement.objects.create(doctor=erion, valid_from=start, method="work", release="full")
    DoctorAgreement.objects.create(doctor=fatos, valid_from=start, method="salary", fixed_amount=D(50000),
                                   fixed_currency="ALL")

    def visit(day, currency, doctor, rows):
        v = Visit.objects.create(person=patient, status=Visit.Status.DONE, date=day, currency=currency, doctor=doctor,
                                 pricing=Visit.Pricing.CONFIRMED)
        for name, price, who in rows:
            VisitItem.objects.create(visit=v, name=name, unit_price=D(price), doctor=who)
        return v

    def lab(v, amount, doctor, day):
        return Expense.objects.create(person=patient, visit=v, category=Expense.Category.LAB, amount=D(amount),
                                      currency=v.currency, doctor=doctor, date=day, status=Expense.Status.PLANNED)

    v1 = visit(date(2026, 6, 5), "ALL", drita, [("Mbushje", 6000, drita), ("Pastrim", 3000, erion)])
    v2 = visit(date(2026, 6, 20), "EUR", erion, [("Kurorë", 500, erion), ("Konsultë", 100, fatos)])
    lab(v1, 1500, erion, v1.date)
    lab(v2, 100, erion, v2.date)
    first = ledger.post(patient, D(4500), "ALL", visit=v1, date=date(2026, 6, 5))
    ledger.post(patient, D(240), "EUR", visit=v2, date=date(2026, 6, 20))
    ledger.post(patient, D(4500), "ALL", visit=v1, date=date(2026, 7, 3), confirm_duplicate=True)
    ledger.post(patient, D(360), "EUR", visit=v2, date=date(2026, 7, 10))
    ledger.refund_service(first, D(900), reason="check", by="owner", date=date(2026, 7, 20))
    return drita, erion, fatos, v1, lab


def lines(result):
    """{(doctor name, currency): (work, costs, wage, carried, pay)}."""
    return {(r["doctor"].name.split()[0], r["currency"]): (
        r["own_work"] + r["other_work"], r["lab"], r["fixed"], r.get("carried", D(0)), r["total"])
        for r in result["rows"]}


def test_hand_numbers_month_by_month(arta):
    case(arta)
    june, july = agreements.period_pay(*JUN), agreements.period_pay(*JUL)
    assert lines(june) == {
        ("Drita", "ALL"): (D(3000), D(0), D(0), D(0), D(3000)),
        ("Erion", "ALL"): (D(1500), D(0), D(0), D(0), D(0)),
        ("Erion", "EUR"): (D(200), D(0), D(0), D(0), D(0)),
        ("Fatos", "EUR"): (D(40), D(0), D(0), D(0), D(0)),
        ("Fatos", "ALL"): (D(0), D(0), D(50000), D(0), D(50000)),
    }
    assert sorted((h["doctor"].name, h["amount"], h["left"], h["currency"]) for h in june["held"]) == [
        ("Erion Sintetik", D(400), D(360), "EUR"), ("Erion Sintetik", D(1500), D(4500), "ALL")]
    assert lines(july) == {
        ("Drita", "ALL"): (D(2400), D(0), D(0), D(0), D(2400)),
        ("Erion", "ALL"): (D(1200), D(1500), D(0), D(0), D(1200)),
        ("Erion", "EUR"): (D(300), D(100), D(0), D(0), D(400)),
        ("Fatos", "EUR"): (D(60), D(0), D(0), D(0), D(0)),
        ("Fatos", "ALL"): (D(0), D(0), D(50000), D(0), D(50000)),
    }
    assert july["held"] == []
    both = lines(agreements.period_pay(JUN[0], JUL[1]))
    assert {k: v[4] for k, v in both.items()} == {("Drita", "ALL"): D(5400), ("Erion", "ALL"): D(1200),
                                                  ("Erion", "EUR"): D(400), ("Fatos", "EUR"): D(0),
                                                  ("Fatos", "ALL"): D(100000)}
    # the clinic per currency, never added together: collected, doctors' pay, what it keeps (before its own costs)
    clinic = {c["currency"]: (c["collected"], c["doctors"], c["keeps"])
              for c in agreements.preview(*JUN)["clinic"]}
    assert clinic == {"ALL": (D(4500), D(53000), D(-48500)), "EUR": (D(240), D(0), D(240))}


def test_closed_june_then_a_late_lab_bill(arta, client, django_user_model):
    drita, _erion, _fatos, v1, lab = case(arta)
    owner = django_user_model.objects.create_superuser("owner-check", password="x" * 12)
    ledger.close_day(date(2026, 6, 30), {"ALL": D(4500), "EUR": D(240)}, user=owner, monthly=True)
    lab(v1, 600, drita, date(2026, 6, 6))  # the bill arrives after the close

    assert lines(agreements.preview(*JUN))[("Drita", "ALL")][4] == D(2700)  # the records as they are now
    june = agreements.period_pay(*JUN)
    assert lines(june)[("Drita", "ALL")] == (D(3000), D(0), D(0), D(0), D(3000))  # kept at its close
    assert any("06.2026 is closed" in f and "-300" in f for f in june["flags"])
    july = agreements.period_pay(*JUL)
    assert lines(july)[("Drita", "ALL")] == (D(2400), D(300), D(0), D(-300), D(1800))
    assert lines(agreements.period_pay(JUN[0], JUL[1]))[("Drita", "ALL")][4] == D(4800)  # = 6,000 × 0.9 − 600

    client.force_login(owner)
    page = client.get(reverse("finance:doctors") + "?period=custom&from=2026-07-01&to=2026-07-31")
    assert page.status_code == 200 and lines(page.context["pay"]) == lines(july)
    assert "Pay under the agreements" in page.content.decode()
