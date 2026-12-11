"""Doctors' money (Finances → Doctors): each doctor's share of what patients paid for their treatments, what the clinic
paid them, and what one doctor owes another when treating another doctor's patient."""

from datetime import date
from decimal import Decimal as D

import pytest
from django.urls import reverse

from apps.clinic.models import Doctor
from apps.core.models import ClinicSettings, ExchangeRate
from apps.finance.models import DoctorPayout, Payment
from apps.finance.services import doctors_money
from apps.people.models import Person
from apps.visits.models import Visit

pytestmark = pytest.mark.django_db


@pytest.fixture
def clinic():
    ExchangeRate.objects.create(all_per_eur=D("100"))
    settings = ClinicSettings.get()
    settings.referral_pct = D("10")
    settings.save()
    eda = Doctor.objects.create(name="Eda T", share_pct=D("40"))
    bisera = Doctor.objects.create(name="Bisera T", share_pct=D("50"))
    return eda, bisera


def visit(person, doctor, day, number=1):
    return Visit.objects.create(person=person, number=number, status=Visit.Status.DONE, date=day, doctor=doctor)


def pay(person, v, amount, currency="ALL", **extra):
    return Payment.objects.create(person=person, visit=v, amount=D(amount), currency=currency, date=v.date, **extra)


def row(money, doctor):
    return next(r for r in money["rows"] if r["doctor"] == doctor)


def test_shares_referrals_and_payouts(clinic):
    eda, bisera = clinic
    arta = Person.objects.create(first_name="Arta")  # Eda's patient: her first visit was with Eda
    pay(arta, visit(arta, eda, date(2026, 1, 5)), "10000")
    second = visit(arta, bisera, date(2026, 2, 1), number=2)
    pay(arta, second, "20000")
    pay(arta, second, "2000", kind=Payment.Kind.REFUND)
    pay(arta, second, "5000", status=Payment.Status.EXPECTED)  # not paid yet: counts nothing
    blerim = Person.objects.create(first_name="Blerim")
    pay(blerim, visit(blerim, eda, date(2026, 2, 3)), "100", currency="EUR")
    DoctorPayout.objects.create(to_doctor=eda, amount=D("3000"), date=date(2026, 2, 10))
    DoctorPayout.objects.create(to_doctor=eda, from_doctor=bisera, amount=D("400"), date=date(2026, 2, 10))

    money = doctors_money()
    assert row(money, eda)["share"] == {"ALL": D("4000.00"), "EUR": D("40.00")}  # currencies never added together
    assert row(money, eda)["still"] == {"ALL": D("1000.00"), "EUR": D("40.00")}
    assert row(money, bisera)["received"] == {"ALL": D("18000.00")}
    assert row(money, bisera)["share"] == {"ALL": D("9000.00")}
    # Bisera treated Eda's patient: 10% of her 9,000 share = 900, of which 400 already handed over
    assert [(o["from"], o["to"], o["amount"], o["currency"]) for o in money["owing"]] == [(bisera, eda, D("500.00"), "ALL")]
    assert row(money, eda)["patients"] == 2 and row(money, bisera)["patients"] == 1

    january = doctors_money(date(2026, 1, 1), date(2026, 1, 31))
    assert row(january, eda)["share"] == {"ALL": D("4000.00")} and january["owing"] == []


def test_debts_in_both_directions_are_netted(clinic):
    eda, bisera = clinic
    a, b = Person.objects.create(first_name="A"), Person.objects.create(first_name="B")
    pay(a, visit(a, eda, date(2026, 1, 1)), "1000")
    pay(a, visit(a, bisera, date(2026, 1, 2), 2), "20000")  # Bisera owes Eda 10% of 10,000 = 1,000
    pay(b, visit(b, bisera, date(2026, 1, 1)), "1000")
    pay(b, visit(b, eda, date(2026, 1, 2), 2), "10000")  # Eda owes Bisera 10% of 4,000 = 400
    owing = doctors_money()["owing"]
    assert [(o["from"], o["to"], o["amount"]) for o in owing] == [(bisera, eda, D("600.00"))]


def test_no_share_set_counts_nothing_and_is_flagged(clinic):
    gelda = Doctor.objects.create(name="Gelda T")
    p = Person.objects.create(first_name="P")
    pay(p, visit(p, gelda, date(2026, 1, 1)), "5000")
    money = doctors_money()
    assert row(money, gelda)["share"] == {} and gelda in money["missing_pct"]


def test_no_referral_when_the_clinic_sets_zero(clinic):
    eda, bisera = clinic
    settings = ClinicSettings.get()
    settings.referral_pct = D("0")
    settings.save()
    p = Person.objects.create(first_name="P")
    pay(p, visit(p, eda, date(2026, 1, 1)), "1000")
    pay(p, visit(p, bisera, date(2026, 1, 2), 2), "1000")
    assert doctors_money()["owing"] == []


def test_page_records_a_payout_and_is_admin_only(client, django_user_model, clinic):
    eda, _bisera = clinic
    client.force_login(django_user_model.objects.create_user("reception", password="x" * 12))
    assert client.get(reverse("finance:doctors")).status_code == 403
    client.force_login(django_user_model.objects.create_user("coord", password="x" * 12, is_staff=True))
    response = client.post(reverse("finance:doctors"), {"action": "pay", "date": "2026-02-10", "to_doctor": eda.pk,
                                                         "from_doctor": "", "amount": "2500", "currency": "ALL"})
    assert response.status_code == 302
    assert DoctorPayout.objects.get().to_doctor == eda
    assert "Eda T" in client.get(reverse("finance:doctors"), {"period": "all"}).content.decode()


def test_settings_save_shares_and_referral(client, django_user_model, clinic):
    eda, bisera = clinic
    client.force_login(django_user_model.objects.create_user("coord", password="x" * 12, is_staff=True))
    doctors = list(Doctor.objects.all())
    data = {"form-TOTAL_FORMS": str(len(doctors)), "form-INITIAL_FORMS": str(len(doctors)), "referral_pct": "15"}
    for i, d in enumerate(doctors):
        data.update({f"form-{i}-id": d.pk, f"form-{i}-name": d.name, f"form-{i}-active": "on", f"form-{i}-order": d.order,
                     f"form-{i}-share_pct": "35" if d == eda else (d.share_pct or "")})
    assert client.post(reverse("clinic:doctors"), data).status_code == 302
    eda.refresh_from_db()
    assert eda.share_pct == D("35") and ClinicSettings.get().referral_pct == D("15")


def test_two_doctors_on_one_visit_are_each_paid_for_their_own_work(clinic):
    """Owner, 2026-12-11: Eda pulls 4 teeth, Bisera does 4 fillings on Eda's patient: each earns on their own work."""
    from apps.visits.models import VisitItem

    eda, bisera = clinic
    arta = Person.objects.create(first_name="Arta")
    v = visit(arta, eda, date(2026, 2, 1))
    VisitItem.objects.create(visit=v, name="Heqje", quantity=4, unit_price=D("2500"))  # 10,000 by the visit's doctor
    VisitItem.objects.create(visit=v, name="Mbushje", quantity=4, unit_price=D("7500"), doctor=bisera)  # 30,000
    pay(arta, v, "20000")  # half paid so far: split 1 : 3 like the work
    money = doctors_money()
    assert row(money, eda)["received"] == {"ALL": D("5000.00")} and row(money, eda)["share"] == {"ALL": D("2000.00")}
    assert row(money, bisera)["received"] == {"ALL": D("15000.00")} and row(money, bisera)["share"] == {"ALL": D("7500.00")}
    # Arta is Eda's patient: Bisera owes Eda 10% of her share
    assert [(o["from"], o["to"], o["amount"]) for o in money["owing"]] == [(bisera, eda, D("750.00"))]


def test_doctor_code_opens_only_their_own_money(client, django_user_model, clinic):
    from apps.visits.models import VisitItem

    eda, bisera = clinic
    eda.set_code("1234")
    eda.save()
    arta = Person.objects.create(first_name="Arta", last_name="Kodi")
    v = visit(arta, bisera, date.today())
    VisitItem.objects.create(visit=v, name="Mbushje e Biseres", unit_price=D("1000"))
    VisitItem.objects.create(visit=v, name="Heqje e Edes", unit_price=D("3000"), doctor=eda)
    client.force_login(django_user_model.objects.create_user("reception", password="x" * 12))
    assert client.get(reverse("finance:overview"))["Location"] == reverse("finance:mine")
    page = client.get(reverse("finance:mine")).content.decode()
    assert 'name="code"' in page and "Heqje" not in page
    client.post(reverse("finance:mine"), {"code": "9999"})
    assert "Wrong code." in client.get(reverse("finance:mine")).content.decode()
    client.post(reverse("finance:mine"), {"code": "1234"})
    page = client.get(reverse("finance:mine"), {"period": "all"}).content.decode()
    assert "Eda T" in page and "Heqje e Edes" in page and "Mbushje e Biseres" not in page
    client.post(reverse("finance:mine"), {"action": "lock"})
    assert 'name="code"' in client.get(reverse("finance:mine")).content.decode()


def test_wrong_codes_lock_the_page_for_a_while(client, django_user_model, clinic):
    from django.core.cache import cache

    eda, _bisera = clinic
    eda.set_code("1234")
    eda.save()
    user = django_user_model.objects.create_user("guess", password="x" * 12)
    client.force_login(user)
    cache.delete(f"doctor-code-tries:{user.pk}")
    for _ in range(5):
        client.post(reverse("finance:mine"), {"code": "0000"})
    client.post(reverse("finance:mine"), {"code": "1234"})  # even the right code waits now
    assert 'name="code"' in client.get(reverse("finance:mine")).content.decode()
    cache.delete(f"doctor-code-tries:{user.pk}")


def test_settings_set_a_code_never_shown_and_unique(client, django_user_model, clinic):
    eda, bisera = clinic
    client.force_login(django_user_model.objects.create_user("coord", password="x" * 12, is_staff=True))
    doctors = list(Doctor.objects.all())

    def save(codes):
        data = {"form-TOTAL_FORMS": str(len(doctors)), "form-INITIAL_FORMS": str(len(doctors)), "referral_pct": "10"}
        for i, d in enumerate(doctors):
            data.update({f"form-{i}-id": d.pk, f"form-{i}-name": d.name, f"form-{i}-active": "on", f"form-{i}-order": d.order,
                         f"form-{i}-share_pct": d.share_pct or "", f"form-{i}-new_code": codes.get(d, "")})
        return client.post(reverse("clinic:doctors"), data)

    assert save({eda: "4321"}).status_code == 302
    assert Doctor.by_code("4321") == eda and "4321" not in Doctor.objects.get(pk=eda.pk).code
    assert save({bisera: "4321"}).status_code == 200 and Doctor.by_code("4321") == eda  # taken: refused
    assert save({}).status_code == 302 and Doctor.by_code("4321") == eda  # empty keeps the code
    from apps.audit.models import AuditLog
    assert not any("code" in log.changes for log in AuditLog.objects.all())  # never in the history
