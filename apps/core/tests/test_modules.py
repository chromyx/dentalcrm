"""P2c: module access from the package the copy holds. Synthetic clinic and people only."""

from html import unescape

import pytest
from django.test import override_settings
from django.urls import reverse

from apps.core import modules, plans
from apps.core.models import ClinicPackage
from apps.people.models import Lead, Person
from apps.people.services import make_patient

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("no_plan_in_settings")]

NOT_IN_PLAN = "Not in this clinic's plan"
LEADS = ["people:lead_list", "people:lead_board", "people:lead_excel", "people:lead_create"]
CORE = ["clinic:home", "people:patient_list", "finance:overview", "visits:calendar", "core:settings", "core:home"]


@pytest.fixture
def no_plan_in_settings():
    with override_settings(KARTELA_PLAN="", KARTELA_CONFIG_VERSION=0):
        yield


@pytest.fixture
def owner(client, django_user_model):
    client.force_login(django_user_model.objects.create_superuser("owner", password="x" * 12))
    return client


@pytest.fixture
def arta():
    person = Person.objects.create(first_name="Arta", last_name="Test")
    make_patient(person)
    return person


def plan(name, **overrides):
    row = ClinicPackage.objects.filter(pk=1).first() or ClinicPackage()
    row.plan, row.module_overrides, row.config_version = name, overrides, row.config_version + 1
    row.save()


def menu(client):
    return {item.slug for item in client.get(reverse("core:settings")).context["nav_items"]}


def blocked(response):
    return response.status_code == 403 and NOT_IN_PLAN in unescape(response.content.decode())


def test_a_copy_without_a_plan_keeps_every_module(owner):
    assert modules.enabled() - set(modules.OWN) == set(plans.MODULES)
    for name in ["quotations:list", "marketing:campaigns", "marketing:meta", *LEADS]:
        assert owner.get(reverse(name)).status_code in (200, 302), name  # lead_excel sends to Settings → Data
    assert {"leads", "quotations", "campaigns"} <= menu(owner)


def test_klinika_blocks_the_pages_of_every_module_for_every_role(owner, arta, django_user_model, client):
    plan("klinika")
    assert modules.enabled() - set(modules.OWN) == set()
    for name in ["quotations:list", "marketing:campaigns", "marketing:spend_new", "marketing:meta", *LEADS]:
        assert blocked(owner.get(reverse(name))), name
    assert blocked(owner.post(reverse("quotations:create", args=[arta.pk])))  # a save, not only the page
    for name in CORE:
        assert owner.get(reverse(name)).status_code == 200, name
    assert not {"leads", "quotations", "campaigns"} & menu(owner) and "clinic" in menu(owner)
    today = owner.get(reverse("core:home")).content.decode()
    assert 'id="newleads"' not in today and 'id="waiting"' not in today

    client.force_login(django_user_model.objects.create_user("reception", password="x" * 12))
    assert blocked(client.get(reverse("quotations:list")))  # Staff normally open preventivi


def test_preventiva_works_without_leads(owner, arta):
    plan("klinika", preventiva=True)
    assert owner.get(reverse("quotations:list")).status_code == 200
    assert owner.post(reverse("quotations:create", args=[arta.pk])).status_code == 302
    assert blocked(owner.get(reverse("people:lead_board")))
    tabs = [key for key, _l, _s in owner.get(reverse("people:detail", args=[arta.pk])).context["tabs"]]
    assert "preventivs" in tabs and {"quotations"} == menu(owner) & {"leads", "quotations", "campaigns"}


def test_pro_to_klinika_hides_without_deleting_and_back_to_pro_shows_it_again(owner, arta):
    plan("pro")
    owner.post(reverse("quotations:create", args=[arta.pk]))
    version = arta.quotations.get().versions.get()
    lea = Person.objects.create(first_name="Lea")
    Lead.objects.create(person=lea)
    file = reverse("people:detail", args=[arta.pk])

    plan("klinika")
    page = owner.get(file, {"tab": "preventivs"})
    assert page.context["tab"] == "overview" and "preventivs" not in [t[0] for t in page.context["tabs"]]
    assert reverse("quotations:create", args=[arta.pk]) not in page.content.decode()
    assert blocked(owner.get(reverse("quotations:version", args=[version.pk])))
    assert blocked(owner.get(reverse("quotations:pdf", args=[version.pk])))
    assert blocked(owner.get(reverse("people:detail", args=[lea.pk])))  # a lead-only person is kept, not shown
    assert arta.quotations.count() == 1 and Lead.objects.filter(person=lea).count() == 1

    plan("pro")
    assert owner.get(reverse("quotations:version", args=[version.pk])).status_code == 200
    assert owner.get(file, {"tab": "preventivs"}).context["tab"] == "preventivs"
    assert owner.get(reverse("people:detail", args=[lea.pk])).status_code == 200


def test_jobs_of_a_module_that_is_off_do_nothing(monkeypatch):
    from apps.marketing import services as meta
    from apps.marketing import tasks as meta_tasks
    from apps.quotations import services as quotes
    from apps.quotations import tasks as quote_tasks

    calls = []
    monkeypatch.setattr(meta, "sync_leads", lambda: calls.append("leads"))
    monkeypatch.setattr(meta, "sync_spend", lambda: calls.append("spend"))
    monkeypatch.setattr(meta, "import_everything", lambda: calls.append("import"))
    monkeypatch.setattr(quotes, "expire_overdue", lambda: calls.append("expire") or 0)

    def run_all():
        meta_tasks.sync_leads()
        meta_tasks.sync_spend()
        meta_tasks.import_everything()
        quote_tasks.expire_preventivs()

    plan("klinika", preventiva=False, leads=True)  # Leads on, Meta off: no Meta job
    run_all()
    assert calls == []
    plan("klinika", preventiva=True, leads=True, meta=True)
    run_all()
    assert calls == ["leads", "spend", "import", "expire"]


def test_no_new_travel_or_advertising_rows_while_the_module_is_off(arta):
    from apps.finance.forms import ExpenseForm

    plan("klinika")
    choices = {value for value, _label in ExpenseForm(person=arta).fields["category"].choices}
    assert not {"flight", "hotel", "transfer", "lead"} & choices and {"xray", "other"} <= choices
    plan("klinika", leads=True, travel=True)
    choices = {value for value, _label in ExpenseForm(person=arta).fields["category"].choices}
    assert {"flight", "hotel", "transfer", "lead"} <= choices


def test_lead_only_people_and_preventivi_leave_search_while_their_module_is_off(owner, arta):
    lea = Person.objects.create(first_name="Lea", last_name="Only")
    Lead.objects.create(person=lea)
    file = reverse("people:detail", args=[lea.pk])
    plan("klinika")
    assert file not in owner.get(reverse("people:search"), {"q": "Lea"}).content.decode()
    plan("pro")
    assert file in owner.get(reverse("people:search"), {"q": "Lea"}).content.decode()
