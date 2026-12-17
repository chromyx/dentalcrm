"""K1a: an optional treatment plan in the patient file (F3b_cutoff_K1a.md). Phases proposed → accepted → completed by
hand, the patient's own visits linked as they are, money read only from those visits. Synthetic only."""

import re
import threading
from datetime import date
from decimal import Decimal

import pytest
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import connection, transaction
from django.test import override_settings
from django.urls import reverse
from django.utils import translation

from apps.audit.models import AuditLog
from apps.core.models import ExchangeRate
from apps.core.models import ClinicPackage
from apps.finance import ledger
from apps.finance.models import Payment
from apps.finance.services import visit_money
from apps.people.models import Person
from apps.people.services import make_patient
from apps.visits import services
from apps.visits.models import PlanPhase, TreatmentPlan, Visit, VisitItem

pytestmark = pytest.mark.django_db
D = Decimal
DAY = date(2026, 3, 10)


@pytest.fixture(autouse=True)
def english():
    with translation.override("en"):
        yield


@pytest.fixture
def arta():
    ExchangeRate.objects.create(all_per_eur=D("100"))
    p = Person.objects.create(first_name="Arta", last_name="Sintetike")
    make_patient(p)
    return p


def planned(person, price, number, status=Visit.Status.PROJECTED, pricing=Visit.Pricing.CONFIRMED, day=DAY):
    v = Visit.objects.create(person=person, number=number, status=status, date=day, pricing=pricing, currency="EUR")
    VisitItem.objects.create(visit=v, name="Implant", unit_price=price)
    return v


def progress(plan):
    visits = list(plan.person.visits.all())
    for v in visits:
        v.money = visit_money(v)
    return services.plan_progress(plan, visits)


def eur(plan):
    return dict(progress(plan)["money"]).get("EUR")


def two_stage(arta):
    """€1,000 in two stages, delivered in separate visits of €600 and €400."""
    plan = services.new_treatment_plan(arta, "Implants", "Stage 1\nStage 2")
    one, two = plan.phases.all()
    v1, v2 = planned(arta, 600, 1), planned(arta, 400, 2, day=date(2026, 4, 10))
    v1, v2 = services.link_visit(one, v1.pk), services.link_visit(two, v2.pk)  # fresh rows, as a page would load them
    return plan, one, two, v1, v2


def test_the_1000_plan_charges_only_finished_visits(arta):
    plan = services.new_treatment_plan(arta, "Implants", "Stage 1\nStage 2")
    one, two = plan.phases.all()
    v1, v2 = planned(arta, 600, 1), planned(arta, 400, 2, day=date(2026, 4, 10))
    before = ledger.balances(arta)  # the patient file as it was (planned visits only as planned, never owed)
    v1, v2 = services.link_visit(one, v1.pk), services.link_visit(two, v2.pk)
    services.set_phase_status(one, "accept")
    services.set_phase_status(two, "accept")
    assert not Payment.objects.exists() and ledger.balances(arta) == before  # proposal, acceptance, links: no charge
    m = eur(plan)
    assert (m["planned"], m["chargeable"], m["left"], m["not_done"]) == (D(1000), D(0), D(0), D(1000))
    v1 = services.mark_done(Visit.objects.get(pk=v1.pk))
    m = eur(plan)
    assert (m["chargeable"], m["left"], m["not_done"]) == (D(600), D(600), D(400))
    ledger.post(arta, D(600), "EUR", visit=Visit.objects.get(pk=v1.pk), date=DAY)
    m = eur(plan)
    assert (m["paid"], m["left"], m["planned"] - m["paid"]) == (D(600), D(0), D(400))  # €600 paid leaves €400
    services.mark_done(Visit.objects.get(pk=v2.pk))
    m = eur(plan)
    assert (m["planned"], m["chargeable"], m["paid"], m["left"]) == (D(1000), D(1000), D(600), D(400))
    assert ledger.balances(arta)["EUR"]["remaining"] == D(400)  # the patient's file says the same, never more


def test_reopening_and_pressing_twice_never_count_twice(arta):
    plan, one, _two, v1, _v2 = two_stage(arta)
    services.mark_done(v1)
    for _ in range(2):
        services.link_visit(one, v1.pk)  # pressed twice
        services.set_phase_status(one, "accept")
    services.set_phase_status(one, "complete")
    services.set_phase_status(one, "reopen")
    services.set_phase_status(one, "complete")
    assert eur(plan)["chargeable"] == D(600)
    assert PlanPhase.objects.get(pk=one.pk).status == "completed"
    with pytest.raises(ValidationError):
        services.set_phase_status(one, "accept")  # completed is reopened first, never jumps back to proposed


def test_a_visit_is_in_one_phase_and_one_patient_only(arta):
    plan, one, two, v1, _v2 = two_stage(arta)
    with pytest.raises(ValidationError, match="another phase"):
        services.link_visit(two, v1.pk)
    other = Person.objects.create(first_name="Besa", last_name="Sintetike")
    foreign = planned(other, 900, 1)
    with pytest.raises(ValidationError, match="not one of this patient's"):
        services.link_visit(one, foreign.pk)
    assert Visit.objects.get(pk=foreign.pk).phase is None
    services.unlink_visit(one, v1.pk)
    services.link_visit(two, v1.pk)  # removed first, then moved
    assert eur(plan)["planned"] == D(1000)


def test_free_awaiting_and_preventiv_visits_keep_their_own_money(arta):
    plan = services.new_treatment_plan(arta, "Mixed", "One")
    phase = plan.phases.get()
    free = planned(arta, 300, 1, status=Visit.Status.DONE, pricing=Visit.Pricing.FREE)
    waiting = planned(arta, 200, 2, status=Visit.Status.DONE, pricing=Visit.Pricing.AWAITING)
    for v in (free, waiting):
        services.link_visit(phase, v.pk)
    p = progress(plan)
    assert p["awaiting"] == 1 and dict(p["money"])["EUR"]["chargeable"] == D(0)
    assert Visit.objects.get(pk=waiting.pk).pricing == Visit.Pricing.AWAITING  # linking changed nothing on it
    assert list(VisitItem.objects.filter(visit=waiting).values_list("unit_price", flat=True)) == [D(200)]


def test_linking_keeps_the_visit_as_it_is_and_old_visits_stay_unlinked(arta):
    old = planned(arta, 500, 1, status=Visit.Status.DONE)
    before = {f: getattr(old, f) for f in ("date", "doctor_id", "currency", "status", "pricing", "discount")}
    plan = services.new_treatment_plan(arta, "Later", "One")
    assert Visit.objects.filter(phase__isnull=False).count() == 0  # nothing old is converted
    services.link_visit(plan.phases.get(), old.pk)
    old.refresh_from_db()
    assert {f: getattr(old, f) for f in before} == before and visit_money(old)["total"] == D(500)
    assert AuditLog.objects.filter(content_type__model="treatmentplan", object_id=str(plan.pk)).exists()


def test_progress_and_next_step(arta):
    plan, one, two, v1, v2 = two_stage(arta)
    p = progress(plan)
    assert (p["done"], p["linked"], p["completed"], p["next"]["phase"], p["next"]["visit"]) == (0, 2, 0, one, v1)
    services.mark_done(v1)  # the visit is done; the phase still waits for the clinician's "Completed"
    assert progress(plan)["next"]["phase"] == one and PlanPhase.objects.get(pk=one.pk).status == "proposed"
    services.set_phase_status(one, "accept")
    services.set_phase_status(one, "complete")
    p = progress(plan)
    assert (p["done"], p["completed"], p["next"]["phase"], p["next"]["visit"]) == (1, 1, two, v2)


def test_the_same_page_makes_one_plan_and_needs_a_phase(arta):
    a = services.new_treatment_plan(arta, "Implants", "One\nTwo", "k1")
    assert services.new_treatment_plan(arta, "Implants", "One\nTwo", "k1") == a
    assert TreatmentPlan.objects.count() == 1 and a.phases.count() == 2
    with pytest.raises(ValidationError):
        services.new_treatment_plan(arta, "Empty", "  \n ")
    other = Person.objects.create(first_name="Besa", last_name="Sintetike")
    with pytest.raises(ValidationError):
        services.new_treatment_plan(other, "Implants", "One", "k1")


@pytest.mark.django_db(transaction=True)
def test_two_desks_linking_at_once_link_once(arta):
    plan = services.new_treatment_plan(arta, "Implants", "One\nTwo")
    one, two = plan.phases.all()
    v = planned(arta, 600, 1)
    ready, results = threading.Barrier(3), []

    def desk(phase):
        try:
            ready.wait(10)
            results.append(services.link_visit(phase, v.pk).phase_id)
        except ValidationError as exc:
            results.append(exc)
        finally:
            connection.close()

    threads = [threading.Thread(target=desk, args=(p,)) for p in (one, one, two)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(20)
    phase = Visit.objects.get(pk=v.pk).phase_id
    assert phase in (one.pk, two.pk)
    assert sum(r == phase for r in results) >= 1 and all(r == phase or isinstance(r, ValidationError) for r in results)


# ---------- the Visits tab ----------

@pytest.fixture
def staff(client, django_user_model):
    client.force_login(django_user_model.objects.create_user("reception", password="x" * 12))
    return client


def tab(client, person):
    return client.get(reverse("people:detail", args=[person.pk]) + "?tab=visits").content.decode()


def test_no_plan_path_stays_as_it_was(staff, arta):
    page = tab(staff, arta)
    assert "+ New visit" in page and "Treatment plan in phases" in page and "Stage" not in page


def test_the_tab_creates_links_and_shows_progress(staff, arta):
    v1 = planned(arta, 600, 1)
    staff.post(reverse("visits:treatment_plan_new", args=[arta.pk]),
               {"title": "Implants", "phases": "Stage 1\nStage 2", "request_key": "page-1"})
    staff.post(reverse("visits:treatment_plan_new", args=[arta.pk]),
               {"title": "Implants", "phases": "Stage 1\nStage 2", "request_key": "page-1"})  # a double press
    plan = TreatmentPlan.objects.get()
    one = plan.phases.first()
    url = reverse("visits:treatment_plan", args=[plan.pk])
    staff.post(url, {"action": "link", "phase": one.pk, "visit": v1.pk})
    staff.post(url, {"action": "accept", "phase": one.pk})
    staff.post(url, {"action": "add_phase", "title": "Check-up"})
    page = tab(staff, arta)
    assert "Implants" in page and "Stage 2" in page and "Check-up" in page and "0 of 1 visits done" in page
    assert Visit.objects.get(pk=v1.pk).phase == one and plan.phases.count() == 3
    for lang, words in (("it", "Piano di cura"), ("sq", "Plan trajtimi")):
        staff.cookies[settings.LANGUAGE_COOKIE_NAME] = lang
        assert words in tab(staff, arta)


def test_another_patients_visit_or_plan_is_refused(staff, arta, django_user_model):
    other = Person.objects.create(first_name="Besa", last_name="Sintetike")
    make_patient(other)
    foreign = planned(other, 900, 1)
    plan = services.new_treatment_plan(arta, "Implants", "One")
    url = reverse("visits:treatment_plan", args=[plan.pk])
    staff.post(url, {"action": "link", "phase": plan.phases.get().pk, "visit": foreign.pk})
    assert Visit.objects.get(pk=foreign.pk).phase is None
    others = services.new_treatment_plan(other, "Theirs", "One")
    assert staff.post(url, {"action": "accept", "phase": others.phases.get().pk}).status_code == 404  # not this plan's
    secret = Person.objects.create(first_name="Owner", last_name="Only", owner_only=True)
    hidden = services.new_treatment_plan(secret, "Hidden", "One")
    assert staff.post(reverse("visits:treatment_plan", args=[hidden.pk]),
                      {"action": "add_phase", "title": "x"}).status_code == 404
    assert staff.post(reverse("visits:treatment_plan_new", args=[secret.pk]),
                      {"title": "x", "phases": "y"}).status_code == 404


@override_settings(KARTELA_PLAN="", KARTELA_CONFIG_VERSION=0)
def test_a_clinic_without_preventiva_or_leads_uses_plans(staff, arta):
    package = ClinicPackage.objects.filter(pk=1).first() or ClinicPackage()
    package.plan, package.module_overrides, package.config_version = "klinika", {}, package.config_version + 1
    package.save()
    from apps.core import modules

    assert not modules.on("preventiva") and not modules.on("leads")
    response = staff.post(reverse("visits:treatment_plan_new", args=[arta.pk]), {"title": "Implants", "phases": "One"})
    assert response.status_code == 302 and TreatmentPlan.objects.filter(person=arta).exists()
    assert "Treatment plan in phases" in tab(staff, arta)


# ---------- K1a recheck (K1a_recheck.md): one rule for what is owed, stale edits, "+ Phase" once ----------

def owed_everywhere(client, person):
    """What is owed in EUR on every screen that shows it: plan card, ledger, Visits strip, Money tab, Finances debt
    list, Klinika "Pay what is owed". All must agree."""
    from apps.finance.services import clinic_overview

    url = reverse("people:detail", args=[person.pk])
    visits_ctx = client.get(url + "?tab=visits").context
    money_ctx = client.get(url + "?tab=money").context
    strip = dict(visits_ctx["visit_summary"]["currencies"]).get("EUR", {}).get("remaining", D(0))
    money_tab = dict(money_ctx["balances"]).get("EUR", {}).get("remaining", D(0))
    finances = next((o["owes"].get("EUR", D(0)) for o in clinic_overview("all")["owing"] if o["person"] == person), D(0))
    klinika = client.get(reverse("clinic:pay_debts", args=[person.pk])).context["currencies"]
    collect = sum((v.money["remaining"] for cur, vs, _ in klinika if cur == "EUR" for v in vs), D(0))
    plan = sum((dict(p["money"]).get("EUR", {}).get("left", D(0)) for p in visits_ctx["phase_plans"]), D(0))
    return {"plan": plan, "ledger": ledger.owed(person).get("EUR", D(0)), "strip": strip, "money": money_tab,
            "finances": finances, "klinika": collect}


def test_due_now_follows_finished_work_on_every_screen(staff, arta):
    plan, one, two, v1, v2 = two_stage(arta)
    services.set_phase_status(one, "accept")
    services.set_phase_status(two, "accept")

    def due(amount):
        assert set(owed_everywhere(staff, arta).values()) == {D(amount)}

    due(0)  # proposal, acceptance, links: nothing owed
    services.unlink_visit(two, v2.pk)
    due(0)
    services.link_visit(two, v2.pk)  # linking or removing never changes what is owed
    services.mark_done(Visit.objects.get(pk=v1.pk))
    due(600)
    ledger.post(arta, D(600), "EUR", visit=Visit.objects.get(pk=v1.pk), date=DAY)
    due(0)
    services.unlink_visit(one, v1.pk)
    due(0)
    services.mark_done(Visit.objects.get(pk=v2.pk))
    due(400)
    assert ledger.balances(arta)["EUR"]["planned"] == D(0) and Payment.objects.count() == 1


def test_no_plan_counts_the_same_and_planned_work_is_shown_apart(staff, arta):
    planned(arta, 300, 1, status=Visit.Status.DONE)
    planned(arta, 500, 2, status=Visit.Status.BOOKED)
    planned(arta, 200, 3)  # projected
    row = ledger.balances(arta)["EUR"]
    assert (row["total"], row["remaining"], row["planned"]) == (D(300), D(300), D(700))
    shown = owed_everywhere(staff, arta)
    assert shown.pop("plan") == D(0) and set(shown.values()) == {D(300)}  # no plan: every other screen agrees
    page = tab(staff, arta)
    assert "Planned, not done yet" in page and "€700.00" in page


def test_paid_ahead_is_allocated_not_credit_and_counts_once_when_done(arta):
    v = planned(arta, 400, 1, status=Visit.Status.BOOKED)
    ledger.post(arta, D(100), "EUR", visit=v, date=DAY)  # a prepayment on the planned visit
    ledger.post(arta, D(50), "EUR", date=DAY)  # a deposit with no visit: credit
    row = ledger.balances(arta)["EUR"]
    assert (row["remaining"], row["planned"], row["prepaid"], row["credit"]) == (D(0), D(400), D(100), D(50))
    assert ledger.owed(arta) == {} and ledger.credit(arta) == {"EUR": D(50)}
    services.mark_done(Visit.objects.get(pk=v.pk))
    row = ledger.balances(arta)["EUR"]
    assert (row["total"], row["paid"], row["remaining"], row["planned"], row["prepaid"]) == (D(400), D(100), D(300),
                                                                                             D(0), D(0))
    assert ledger.owed(arta) == {"EUR": D(250)}  # 400 − 100 paid ahead − 50 credit: nothing lost, nothing twice
    assert ledger.received(arta.payments.all()) == {"EUR": D(150)}  # each receipt counted once


def test_currencies_free_and_awaiting_work(arta):
    lek = planned(arta, 10000, 1, status=Visit.Status.DONE)
    lek.currency = "ALL"
    lek.save()
    planned(arta, 500, 2)  # EUR, planned
    planned(arta, 300, 3, status=Visit.Status.DONE, pricing=Visit.Pricing.FREE)
    planned(arta, 200, 4, status=Visit.Status.DONE, pricing=Visit.Pricing.AWAITING)
    assert ledger.owed(arta) == {"ALL": D(10000)}  # never mixed; free and awaiting owe nothing
    assert ledger.balances(arta)["EUR"]["planned"] == D(500)


def test_preventiv_visits_owe_their_share_once_done():
    from apps.visits.tests.test_visits import michele

    person = Person.objects.create(international=True, first_name="Michele", last_name="Sintetiko")
    v1, v2 = services.plan_from_quotation(michele(person))
    assert ledger.owed(person) == {} and ledger.balances(person)["EUR"]["planned"] == v1.share + v2.share
    services.mark_done(Visit.objects.get(pk=v1.pk))
    assert ledger.owed(person) == {"EUR": v1.share}
    assert Visit.objects.get(pk=v2.pk).share == v2.share  # the share itself is untouched


def test_klinika_collection_refuses_a_planned_visit(arta):
    from apps.clinic import services as clinic

    done = planned(arta, 300, 1, status=Visit.Status.DONE)
    later = planned(arta, 400, 2, status=Visit.Status.BOOKED)
    with pytest.raises(ValidationError):
        clinic.pay_visits(arta, {later: D(100)})
    assert not Payment.objects.exists()
    clinic.pay_visits(arta, {done: D(300)})
    assert ledger.owed(arta) == {}


@pytest.mark.parametrize("edit", ["mark_done", "save_visit", "save", "klinika"])
@pytest.mark.parametrize("linked_after_load", [True, False])
def test_a_stale_visit_edit_never_changes_the_phase(arta, edit, linked_after_load):
    from apps.clinic import services as clinic

    phase = services.new_treatment_plan(arta, "Review", "One").phases.get()
    v = planned(arta, 600, 1, status=Visit.Status.BOOKED)
    if not linked_after_load:
        services.link_visit(phase, v.pk)
    stale = Visit.objects.get(pk=v.pk)
    (services.link_visit if linked_after_load else services.unlink_visit)(phase, v.pk)
    expected = phase.pk if linked_after_load else None
    stale.internal_note = "Synthetic note"
    if edit == "mark_done":
        services.mark_done(stale)
    elif edit == "save_visit":
        services.save_visit(stale, [])
    elif edit == "save":
        stale.save()
    else:  # Klinika fills the booked visit of the day
        clinic.record_visit(arta, rows=[{"name": "Check-up", "unit_price": None}], doctor=None, date=DAY,
                            currency="EUR")
    fresh = Visit.objects.get(pk=v.pk)
    assert fresh.phase_id == expected
    if edit != "klinika":
        assert fresh.internal_note == "Synthetic note"  # the edit itself is kept
        logged = AuditLog.objects.filter(content_type__model="visit", object_id=str(v.pk)).order_by("-pk").first()
        assert "phase_id" not in logged.changes  # the history shows no change of phase that did not happen


@pytest.mark.django_db(transaction=True)
def test_a_desk_saving_while_another_links_keeps_both(arta):
    phase = services.new_treatment_plan(arta, "Review", "One").phases.get()
    v = planned(arta, 600, 1, status=Visit.Status.BOOKED)
    stale = Visit.objects.get(pk=v.pk)
    linked, release, errors = threading.Event(), threading.Event(), []

    def linker():
        try:
            with transaction.atomic():
                services.link_visit(phase, v.pk)
                linked.set()
                release.wait(10)  # the link stays uncommitted while the other desk saves
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)
        finally:
            connection.close()

    def editor():
        try:
            linked.wait(10)
            threading.Timer(0.5, release.set).start()
            stale.internal_note = "Synthetic note"
            with transaction.atomic():
                services.save_visit(stale, [])  # waits for the patient, then writes without the phase
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)
        finally:
            connection.close()

    threads = [threading.Thread(target=f) for f in (linker, editor)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(20)
    fresh = Visit.objects.get(pk=v.pk)
    assert not errors and fresh.phase_id == phase.pk and fresh.internal_note == "Synthetic note"


def add_phase_form(client, person):
    form = next(x for x in re.findall(r"<form.*?</form>", tab(client, person), re.S) if 'value="add_phase"' in x)
    return dict(re.findall(r'name="([^"]+)" value="([^"]*)"', form))


def test_the_same_add_phase_form_saves_once_and_a_later_same_name_is_fine(staff, arta):
    plan = services.new_treatment_plan(arta, "Review", "One")
    url = reverse("visits:treatment_plan", args=[plan.pk])
    data = dict(add_phase_form(staff, arta), action="add_phase", title="Second")
    for _ in range(2):
        staff.post(url, data)
    staff.post(url, dict(add_phase_form(staff, arta), action="add_phase", title="Second"))  # newly drawn: a new phase
    assert list(plan.phases.values_list("title", "order")) == [("One", 1), ("Second", 2), ("Second", 3)]
    response = staff.post(url, dict(data, title="Changed"), follow=True)  # the first key, another title
    assert "already saved with other details" in response.content.decode() and plan.phases.count() == 3


def test_a_reused_key_with_other_details_is_refused(arta):
    plan = services.new_treatment_plan(arta, "Review", "One\nTwo", "page-k")
    assert services.new_treatment_plan(arta, "Review", "One\nTwo", "page-k") == plan
    for title, phases in (("Other", "One\nTwo"), ("Review", "One\nThree"), ("Review", "One\nTwo\nThree")):
        with pytest.raises(ValidationError, match="other details"):
            services.new_treatment_plan(arta, title, phases, "page-k")
    phase = services.add_phase(plan, "Three", "form-k")
    assert services.add_phase(plan, "Three", "form-k") == phase
    with pytest.raises(ValidationError, match="other details"):
        services.add_phase(plan, "Four", "form-k")
    other = services.new_treatment_plan(arta, "Second plan", "One")
    with pytest.raises(ValidationError, match="other details"):
        services.add_phase(other, "Three", "form-k")
    assert TreatmentPlan.objects.count() == 2 and plan.phases.count() == 3 and other.phases.count() == 1


@pytest.mark.django_db(transaction=True)
def test_desks_adding_phases_at_once_get_one_each_in_order(arta):
    plan = services.new_treatment_plan(arta, "Review", "One")
    ready, errors = threading.Barrier(4), []

    def desk(key):
        try:
            ready.wait(10)
            services.add_phase(plan, "Next", key)
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)
        finally:
            connection.close()

    threads = [threading.Thread(target=desk, args=(k,)) for k in ("same", "same", "k2", "k3")]
    for t in threads:
        t.start()
    for t in threads:
        t.join(20)
    assert not errors
    assert list(plan.phases.values_list("order", flat=True)) == [1, 2, 3, 4]  # the double press once, no shared place
