"""L1a (docs/kartela/ROADMAP.md §L1, Claude_L1.md): one "+ Cost" from a visit or Finances. The day the money went out
is apart from the day of the work (only clinic-paid cash leaves the drawer, on the day paid; a closed day never
changes); no patient charge unless "Add to the patient's bill" is chosen (one linked "other cost" line, never a
doctor's work, respecting confirmed prices and roles); a double press or two presses at once save once. Synthetic
data, fixed dates."""

from datetime import date
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.urls import reverse

from apps.clinic.models import Doctor
from apps.core.models import ExchangeRate
from apps.finance import ledger, services
from apps.finance.models import ClinicCost, CostMethod, Expense, Payment
from apps.people.models import Person
from apps.visits.models import Visit, VisitItem

pytestmark = pytest.mark.django_db
D = Decimal
MON, FRI = date(2026, 3, 9), date(2026, 3, 13)


@pytest.fixture
def arta():
    ExchangeRate.objects.create(all_per_eur=D("100"))
    return Person.objects.create(first_name="Arta", last_name="Sintetike")


@pytest.fixture
def owner(django_user_model):
    return django_user_model.objects.create_superuser("owner", password="x" * 12)


@pytest.fixture
def admin(client, django_user_model):
    client.force_login(django_user_model.objects.create_user("admin", password="x" * 12, is_staff=True))
    return client


@pytest.fixture
def desk(client, django_user_model):
    client.force_login(django_user_model.objects.create_user("reception", password="x" * 12))
    return client


def visit(person, price="5000", pricing=Visit.Pricing.CONFIRMED, doctor=None):
    v = Visit.objects.create(person=person, status=Visit.Status.DONE, date=MON, pricing=pricing, currency="ALL",
                             doctor=doctor)
    VisitItem.objects.create(visit=v, name="Kurorë", unit_price=None if price is None else D(price))
    return v


def cost(v, **extra):
    data = {"category": "food", "amount": "800", "currency": "ALL", "paid_by": "clinic", "status": "paid",
            "method": "cash", "paid_on": "", "date": MON.isoformat(), "visit": v.pk, "request_key": "k-1"}
    return {**data, **extra}


def url(v):
    return reverse("finance:expense_create", args=[v.person_id]) + f"?visit={v.pk}"


# ---------- quick entry ----------

def test_from_a_visit_the_patient_visit_date_and_currency_are_filled_in(admin, arta):
    v = visit(arta)
    page = admin.get(url(v))
    form = page.context["form"]
    assert (form.initial["visit"], form.initial["currency"], form.initial["date"]) == (v.pk, "ALL", MON)
    html = page.content.decode()
    assert 'class="cost-more"' in html and 'name="request_key"' in html  # supplier, file, note, due date under "More"
    visits_tab = admin.get(reverse("people:detail", args=[arta.pk]) + "?tab=visits").content.decode()
    assert url(v).replace("&", "&amp;") in visits_tab or url(v) in visits_tab  # "+ Cost" on each visit


def test_a_cost_never_charges_the_patient_by_default(admin, arta):
    v = visit(arta)
    response = admin.post(url(v), cost(v))
    assert response.status_code == 302 and response.url.endswith("?tab=visits")
    e = Expense.objects.get()
    assert (e.amount, e.paid_on, e.billed_item) == (D("800"), date.today(), None)  # paid now: today, not the work day
    v.refresh_from_db()
    assert v.items.count() == 1 and v.total == D("5000")


def test_general_cost_from_finances_needs_no_patient(admin):
    ExchangeRate.objects.create(all_per_eur=D("100"))
    assert admin.post(reverse("finance:cost_create"), {
        "kind": "Ilaçe", "amount": "1200", "currency": "ALL", "status": "planned", "method": "",
        "date": MON.isoformat(), "supplier": "Farmaci Sintetike", "request_key": "c-1"}).status_code == 302
    c = ClinicCost.objects.get()
    assert (c.status, c.paid_on) == ("planned", None)  # not paid yet: no day paid, nothing out of any drawer
    assert ledger.day_totals(MON) == {}


# ---------- the day paid ----------

def test_unpaid_on_monday_paid_from_the_drawer_on_friday_counts_on_friday_only(arta):
    e = Expense.objects.create(person=arta, category="lab", amount=D("3000"), currency="ALL", date=MON,
                               status=Expense.Status.PLANNED, method=CostMethod.CASH)
    assert ledger.day_totals(MON) == {}
    e.status, e.paid_on = Expense.Status.PAID, FRI
    e.save()
    assert ledger.day_totals(MON) == {} and ledger.day_totals(FRI)["ALL"]["expenses"] == D("3000")


def test_marked_paid_later_without_a_day_is_paid_today(arta):
    c = ClinicCost.objects.create(kind="Lab", amount=D("40"), currency="EUR", date=MON, status="planned")
    c.status = "paid"
    c.save()
    assert c.paid_on == date.today()


def test_older_rows_keep_their_own_date_and_no_invented_method(admin, arta):
    old = Expense.objects.create(person=arta, category="xray", amount=D("50"), currency="EUR", date=MON)
    assert old.paid_on is None and old.method == "" and old.drawer_day == MON
    data = {"category": "xray", "amount": "50", "currency": "EUR", "paid_by": "clinic", "status": "paid",
            "method": "", "paid_on": "", "date": MON.isoformat(), "description": "Ortopan"}
    assert admin.post(reverse("finance:expense_edit", args=[old.pk]), data).status_code == 302
    old.refresh_from_db()
    assert (old.paid_on, old.method, old.description) == (None, "", "Ortopan")


def test_only_clinic_paid_cash_leaves_the_drawer(arta):
    Expense.objects.create(person=arta, category="hotel", amount=D("90"), currency="EUR", date=MON, paid_on=MON,
                           paid_by=Expense.PaidBy.PATIENT, method=CostMethod.CASH)
    ClinicCost.objects.create(kind="Ujë", amount=D("10"), currency="EUR", date=MON, paid_on=MON,
                              method=CostMethod.CARD)
    assert ledger.day_totals(MON) == {}


def test_a_closed_day_never_changes_but_its_unpaid_cost_can_be_paid_today(arta, owner):
    paid = Expense.objects.create(person=arta, category="food", amount=D("800"), currency="ALL", date=MON,
                                  paid_on=MON, method=CostMethod.CASH)
    unpaid = Expense.objects.create(person=arta, category="lab", amount=D("2000"), currency="ALL", date=MON,
                                    status=Expense.Status.PLANNED, method=CostMethod.CASH)
    ledger.close_day(MON, {"ALL": D("-800")}, user=owner)
    paid.paid_on = FRI
    with pytest.raises(ValidationError):
        paid.save()  # moving cash out of a closed day
    unpaid.status = Expense.Status.PAID
    unpaid.save()  # the work was on the closed Monday, the money goes out today
    assert unpaid.paid_on == date.today()


def test_the_day_paid_is_never_in_the_future(admin, arta):
    v = visit(arta)
    response = admin.post(url(v), cost(v, paid_on="2999-01-01"))
    assert response.status_code == 200 and not Expense.objects.exists()


def test_report_keeps_incurred_paid_out_and_still_to_pay_apart(arta):
    Expense.objects.create(person=arta, category="lab", amount=D("80"), currency="EUR", date=MON,
                           status=Expense.Status.PLANNED, supplier="Lab Sintetik")
    Expense.objects.create(person=arta, category="food", amount=D("800"), currency="ALL", date=date(2026, 2, 27),
                           paid_on=MON)
    Expense.objects.create(person=arta, category="hotel", amount=D("99"), currency="EUR", date=MON,
                           paid_by=Expense.PaidBy.PATIENT)  # the patient's own money: not the clinic's cost
    ClinicCost.objects.create(kind="Ujë", amount=D("1500"), currency="ALL", date=MON)
    report = services.cost_report(date(2026, 3, 1), date(2026, 3, 31))
    assert report["totals"] == {
        "ALL": {"incurred": D("1500"), "paid": D("2300"), "outstanding": D("0")},
        "EUR": {"incurred": D("80"), "paid": D("0"), "outstanding": D("80")}}
    assert report["owed"] == [{"supplier": "Lab Sintetik", "currency": "EUR", "amount": D("80")}]


# ---------- the patient's bill, only on purpose ----------

def test_add_to_the_bill_800_cost_1000_billed_200_only_after_collection(admin, arta):
    gelda = Doctor.objects.create(name="Gelda Sintetike")
    v = visit(arta, doctor=gelda)
    response = admin.post(url(v), cost(v, bill_patient="on", bill_price="1000", description="Drekë"))
    assert response.status_code == 302
    e = Expense.objects.get()
    item = e.billed_item
    assert (item.visit_id, item.unit_price, item.is_extra, item.name) == (v.pk, D("1000"), True, "Drekë")
    v.refresh_from_db()
    assert v.total == D("6000") and Payment.objects.count() == 0  # owed, not received
    assert services.work_split(v) == {gelda: D("5000") / D("6000")}  # the 1 000 is never the doctor's work
    page = admin.get(reverse("finance:expense_edit", args=[e.pk])).content.decode()
    assert 'name="bill_patient"' not in page  # billed once, at the first save


def test_the_patient_paid_the_supplier_directly_nothing_to_bill(admin, arta):
    v = visit(arta)
    response = admin.post(url(v), cost(v, paid_by="patient", bill_patient="on", bill_price="1000"))
    assert response.status_code == 200 and not Expense.objects.exists() and v.items.count() == 1


def test_a_confirmed_total_only_an_administrator_adds_to(desk, arta):
    confirmed, waiting = visit(arta), visit(arta, price=None, pricing=Visit.Pricing.AWAITING)
    response = desk.post(url(confirmed), cost(confirmed, bill_patient="on", bill_price="1000"))
    assert response.status_code == 200 and not Expense.objects.exists() and confirmed.items.count() == 1
    assert desk.post(url(waiting), cost(waiting, bill_patient="on", bill_price="1000",
                                        request_key="k-2")).status_code == 302
    assert waiting.items.filter(is_extra=True, unit_price=D("1000")).count() == 1


def test_free_visits_and_whole_lek(admin, arta):
    free = visit(arta, pricing=Visit.Pricing.FREE)
    assert admin.post(url(free), cost(free, bill_patient="on", bill_price="1000")).status_code == 200
    v = visit(arta)
    assert admin.post(url(v), cost(v, bill_patient="on", bill_price="999.50")).status_code == 200
    assert not Expense.objects.exists() and not VisitItem.objects.filter(is_extra=True).exists()


def test_the_same_press_twice_saves_once(admin, arta):
    v = visit(arta)
    data = cost(v, bill_patient="on", bill_price="1000")
    assert admin.post(url(v), data).status_code == 302
    assert admin.post(url(v), data).status_code == 302
    assert Expense.objects.count() == 1 and v.items.filter(is_extra=True).count() == 1


@pytest.mark.django_db(transaction=True)
def test_two_presses_at_once_save_one_cost_and_one_line(django_user_model):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    from django.db import connections

    ExchangeRate.objects.create(all_per_eur=D("100"))
    person = Person.objects.create(first_name="Besa", last_name="Paralele")
    owner = django_user_model.objects.create_superuser("owner2", password="x" * 12)
    v = visit(person)
    ready = Barrier(2, timeout=15)

    def submit():
        try:
            e = Expense(person=Person.objects.get(pk=person.pk), visit=Visit.objects.get(pk=v.pk), category="food",
                        amount=D("800"), currency="ALL", date=MON, paid_on=MON, method=CostMethod.CASH)
            ready.wait()
            return services.save_expense(e, user=owner, request_key="same-press", bill_price=D("1000")).pk
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        first, second = [pool.submit(submit) for _ in range(2)]
        assert first.result() == second.result()
    assert Expense.objects.count() == 1 and VisitItem.objects.filter(visit=v, is_extra=True).count() == 1
