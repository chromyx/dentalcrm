"""The owner's two doctor-pay rules (2026-12-16): own work minus the costs of that work, or an agreed wage; never a
percentage. One worked example (docs/kartela/DOCTOR_PAY.md, for Codex to reconcile on its own): two doctors on one
visit, a cost tied to one doctor, a cost tied to nobody, a cost in another currency, a cost on no visit, a partial
payment and a refund, a wage in lek, and closed months. Fictional people and amounts only."""

from datetime import date
from decimal import Decimal

import pytest
from django.test import Client
from django.urls import reverse

from apps.clinic.models import Doctor
from apps.finance import agreements, ledger
from apps.finance.forms import DoctorAgreementForm
from apps.finance.models import DayClose, DoctorAgreement, DoctorPayout, Expense
from apps.finance.tests.test_f2b import APR, MAR, MAY, turn_on, work
from apps.finance.tests.test_ledger import arta  # noqa: F401  (fixture: Arta Sintetike, 100 lek = 1 euro)
from apps.visits.models import VisitItem

pytestmark = pytest.mark.django_db
D = Decimal
PLANNED = Expense.Status.PLANNED  # costs the lab bills later: no cash moves, so month closes count only payments


def example(patient):
    """The worked example. Alfa is Arta's own doctor (first visit 01.02); on 10.03 Alfa makes a crown (800 €) and
    Beta a filling (200 €), plus a taxi (100 €, never anyone's work). Gama is paid a wage of 60,000 lek a month."""
    turn_on()
    alfa, beta, gama = (Doctor.objects.create(name=n) for n in ("Alfa Sintetik", "Beta Sintetik", "Gama Sintetik"))
    start = date(2026, 1, 1)
    DoctorAgreement.objects.create(doctor=alfa, valid_from=start, method="work", release="proportional")
    DoctorAgreement.objects.create(doctor=beta, valid_from=start, method="work", release="full")
    DoctorAgreement.objects.create(doctor=gama, valid_from=start, method="salary", fixed_amount=D(60000),
                                   fixed_currency="ALL")
    work(patient, alfa, 0, day=date(2026, 2, 1))
    v = work(patient, alfa, 0)
    v.items.all().delete()
    VisitItem.objects.create(visit=v, name="Kurorë", unit_price=D(800), doctor=alfa)
    VisitItem.objects.create(visit=v, name="Mbushje", unit_price=D(200), doctor=beta)
    VisitItem.objects.create(visit=v, name="Taksi", unit_price=D(100), is_extra=True)

    def cost(category, amount, currency="EUR", **more):
        return Expense.objects.create(person=patient, category=category, amount=D(amount), currency=currency,
                                      date=date(2026, 3, 10), status=PLANNED, **more)

    cost(Expense.Category.LAB, 150, visit=v, doctor=alfa)  # the crown's lab work: Alfa's cost
    cost(Expense.Category.MATERIAL, 40, visit=v)  # no doctor and two doctors worked: nobody's, to review
    cost(Expense.Category.XRAY, 2000, "ALL", visit=v, doctor=beta)  # lek on a euro visit: never converted, to review
    cost(Expense.Category.MATERIAL, 25)  # on no visit: to review
    first = ledger.post(patient, D(550), "EUR", visit=v, date=date(2026, 3, 10))  # half now
    ledger.post(patient, D(550), "EUR", visit=v, date=date(2026, 4, 5), confirm_duplicate=True)  # the rest
    ledger.refund_service(first, D(110), reason="synthetic", by="owner", date=date(2026, 5, 3))  # 10 % back
    return alfa, beta, gama, v


def line(result, doctor, cur="EUR"):
    r = next((x for x in result["rows"] if x["doctor"] == doctor and x["currency"] == cur), None)
    return r and (r["own_work"] + r["other_work"], r["lab"], r["fixed"], r["total"])


def test_worked_example(arta):
    alfa, beta, gama, v = example(arta)
    mar, apr, may = (agreements.preview(*p) for p in (MAR, APR, MAY))
    # Alfa: 800 of work − 150 lab = 650, released with each payment (half, all, then 90 % of the work after the refund; the lab cost never shrinks)
    assert (line(mar, alfa), line(apr, alfa), line(may, alfa)) == (
        (D(400), D(75), D(0), D(325)), (D(400), D(75), D(0), D(325)), (D(-80), D(0), D(0), D(-80)))
    # Beta: 200 of work, nothing taken off (the lek x-ray is never converted), due only once the visit is paid
    assert (line(mar, beta), line(apr, beta), line(may, beta)) == (
        (D(100), D(0), D(0), D(0)), (D(100), D(0), D(0), D(200)), (D(-20), D(0), D(0), D(-20)))
    assert [(h["doctor"], h["amount"], h["left"]) for h in mar["held"]] == [(beta, D(200), D(550))]
    # Gama: the wage once a month, in lek only; Gama has no euro line
    assert [line(r, gama, "ALL") for r in (mar, apr, may)] == [(D(0), D(0), D(60000), D(60000))] * 3
    assert line(mar, gama) is None
    # the clinic in euros: paid for the visit, the taxi part, the doctors' pay, what it keeps (before its costs)
    eur = [next(c for c in r["clinic"] if c["currency"] == "EUR") for r in (mar, apr, may)]
    assert [(c["collected"], c["extras"], c["doctors"], c["keeps"]) for c in eur] == [
        (D(550), D(50), D(325), D(225)), (D(550), D(50), D(525), D(25)), (D(-110), D(-10), D(-100), D(-10))]
    flags = " ".join(mar["flags"])
    assert "40" in flags and "names no doctor and several doctors worked" in flags
    assert "2000" in flags and "another currency" in flags
    assert "25" in flags and "on no visit" in flags
    whole = agreements.preview(date(2026, 3, 1), date(2026, 5, 31))
    assert (line(whole, alfa)[3], line(whole, beta)[3], line(whole, gama, "ALL")[3]) == (D(570), D(180), D(180000))
    assert DoctorPayout.objects.count() == 0  # nothing is paid by itself


def test_setting_the_doctor_on_the_open_cost_takes_it_off(arta):
    alfa, beta, _gama, v = example(arta)
    material = Expense.objects.get(visit=v, category=Expense.Category.MATERIAL)
    material.doctor = beta
    material.save()
    result = agreements.preview(date(2026, 3, 1), date(2026, 5, 31))
    assert line(result, beta)[1:] == (D(40), D(0), D(140))  # 200 × 90 % − 40
    assert line(result, alfa)[3] == D(570)
    assert "names no doctor" not in " ".join(result["flags"])


def test_closed_month_keeps_its_pay_and_later_changes_go_to_the_first_open_month(arta, django_user_model):
    alfa, beta, gama, v = example(arta)
    owner = django_user_model.objects.create_superuser("owner-sint", password="x" * 12)
    ledger.close_day(date(2026, 3, 31), {"EUR": D(550)}, user=owner, monthly=True)
    kept = {(r["doctor"], r["currency"]): r["total"] for r in DayClose.objects.get().doctor_pay["rows"]}
    assert kept == {(alfa.pk, "EUR"): "325.00", (beta.pk, "EUR"): "0.00", (gama.pk, "ALL"): "60000.00"}

    # after the close, an x-ray of 10.03 for Alfa's crown arrives: Alfa's work now costs 170
    Expense.objects.create(person=arta, category=Expense.Category.XRAY, amount=D(20), currency="EUR", visit=v,
                           doctor=alfa, date=date(2026, 3, 12), status=PLANNED)
    assert line(agreements.preview(*MAR), alfa)[3] == D(315)  # the records as they are now
    march = agreements.period_pay(*MAR)
    assert line(march, alfa)[3] == D(325) and march["frozen"][0]["from"] == date(2026, 3, 1)
    assert any("03.2026 is closed" in f and "-10" in f for f in march["flags"])
    april = agreements.period_pay(*APR)
    a = next(r for r in april["rows"] if r["doctor"] == alfa)
    assert (a["carried"], a["total"]) == (D(-10), D(305))  # 315 for April, minus the 10 March kept too much
    spring = agreements.period_pay(date(2026, 3, 1), date(2026, 5, 31))
    assert line(spring, alfa)[3] == line(agreements.preview(date(2026, 3, 1), date(2026, 5, 31)), alfa)[3] == D(550)
    assert line(spring, gama, "ALL")[3] == D(180000)

    # terms covering a closed month stay as they are
    form = DoctorAgreementForm({"doctor": alfa.pk, "valid_from": "2026-03-15", "method": "work", "release": "full"},
                               methods=["work"])
    assert "valid_from" in form.errors
    assert DoctorAgreementForm({"doctor": alfa.pk, "valid_from": "2026-04-01", "method": "work", "release": "full"},
                               methods=["work"]).is_valid()
    c = Client()
    c.force_login(owner)
    c.post(reverse("finance:agreements"), {"action": "archive", "pk": DoctorAgreement.objects.get(doctor=alfa).pk})
    assert DoctorAgreement.objects.filter(doctor=alfa).exists()

    # closing April keeps the carried −10 inside April, so nothing is carried twice
    ledger.close_day(date(2026, 4, 30), {"EUR": D(1100)}, user=owner, monthly=True)
    assert agreements._closed()[1] == {}
    may = agreements.period_pay(*MAY)
    a = next(r for r in may["rows"] if r["doctor"] == alfa)
    assert (a["carried"], a["total"]) == (D(0), D(-80))
    assert line(agreements.period_pay(date(2026, 3, 1), date(2026, 5, 31)), alfa)[3] == D(550)


def test_older_percentage_agreements_are_kept_listed_and_never_counted(arta, client, django_user_model):
    turn_on()
    old = Doctor.objects.create(name="Delta Sintetik")
    DoctorAgreement.objects.create(doctor=old, valid_from=date(2026, 1, 1), method="percent", own_pct=D(30))
    v = work(arta, old, 1000)
    ledger.post(arta, D(1000), "EUR", visit=v, date=date(2026, 3, 10))
    result = agreements.period_pay(*MAR)
    assert result["rows"] == [] and any("percentage" in f for f in result["flags"])
    client.force_login(django_user_model.objects.create_superuser("owner-sint", password="x" * 12))
    page = client.get(reverse("finance:agreements")).content.decode()
    assert "Delta Sintetik" in page and "a percentage: not counted" in page
    assert "Percentage" not in page.split("Pay methods the clinic uses")[1].split("</form>")[0]


def test_off_changes_nothing_and_the_page_shows_the_pay_when_on(arta, client, django_user_model):
    owner = django_user_model.objects.create_superuser("owner-sint", password="x" * 12)
    client.force_login(owner)
    url = reverse("finance:doctors") + "?from=2026-03-01&to=2026-03-31"
    assert b"Pay under the agreements" not in client.get(url).content
    patient = arta
    ledger.post(patient, D(10), "EUR", date=date(2026, 2, 27))
    ledger.close_day(date(2026, 2, 28), {"EUR": D(10)}, user=owner, monthly=True)
    assert DayClose.objects.get().doctor_pay == {}  # off: nothing kept, the month close is as before
    alfa, *_ = example(patient)
    DoctorPayout.objects.create(to_doctor=alfa, amount=D(300), currency="EUR", date=date(2026, 3, 31))
    assert next(r for r in agreements.period_pay(*MAR)["rows"] if r["doctor"] == alfa)["paid"] == D(300)
    page = client.get(url).content.decode()
    assert "Pay under the agreements" in page and "Alfa Sintetik" in page and "names no doctor" in page
