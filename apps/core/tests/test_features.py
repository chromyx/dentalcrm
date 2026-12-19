"""Step 02: the clinic Owner's own feature switches, on top of the package. Synthetic clinic and people only."""

from datetime import datetime, timedelta, timezone as dt_timezone
from decimal import Decimal
from html import unescape

import pytest
from django.core.exceptions import ValidationError
from django.urls import reverse
from django.utils import timezone

from apps.audit.models import AuditLog
from apps.clinic.tests.test_id1_replies import event, original, post, url  # noqa: F401 (fixtures)
from apps.clinic.tests.test_id4_quote_queue import quote  # noqa: F401 (fixture)
from apps.clinic.tests.test_n1_messages import NOW, book, clean_provider, config, patient  # noqa: F401 (fixtures)
from apps.core import modules
from apps.core.models import ClinicModules, ClinicPackage, ClinicSettings
from apps.finance.models import Expense, Payment
from apps.people.models import FollowUp, Lead, Person

from .test_modules import arta, blocked, menu, no_plan_in_settings, owner, plan  # noqa: F401 (fixtures)
from .test_modules_p2 import as_role, sent

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("no_plan_in_settings")]
URL = "/settings/features/"
ALL = set(modules.SWITCHES) - set(modules.OWN)  # the package's modules; the clinic's own switches (A3) stay on


def own(on):
    """The clinic's own switches stay as they are (on): follow-ups only with Quotations, as on the page."""
    return (*on, "lab_mail", "waitlist", *(["quote_followups"] if "preventiva" in on else []))


def choose(*on):
    return modules.save_choice(own(on), modules.token())


def off_by_clinic(response):
    return response.status_code == 403 and "Switched off by the clinic" in unescape(response.content.decode())


def press(client, *on):
    """Continue, then Save, as a person does. Returns the review page's context."""
    review = client.post(URL, {"on": own(on), "token": client.get(URL).context["token"]})
    assert review.status_code == 200, review.headers
    saved = client.post(URL, {"on": review.context["on"], "token": review.context["token"], "confirm": "1"})
    assert saved.status_code == 302
    return {name: [r["key"] for r in review.context[name]] for name in ("go_off", "go_on", "stay_off")}


def test_nothing_changes_until_the_owner_chooses(owner):
    assert ALL <= modules.enabled() and not ClinicModules.objects.exists()
    assert owner.get(URL).status_code == 200 and not ClinicModules.objects.exists()  # looking writes nothing
    plan("klinika", preventiva=True)
    assert modules.enabled() - set(modules.OWN) == {"preventiva"}


def test_leads_take_campaigns_and_meta_along_and_the_page_says_so_before_saving(owner):
    page = owner.get(URL)
    assert "nalytic" not in page.content.decode()  # no report yet: not offered
    review = owner.post(URL, {"on": ALL - {"leads"}, "token": page.context["token"]})
    text = unescape(review.content.decode())
    assert text.count("Also off, because it needs Leads") == 2 and "Nothing is saved yet." in text
    assert modules.enabled() >= ALL  # reviewed, not saved
    assert press(owner, *(ALL - {"leads"}))["go_off"] == ["leads", "campaigns", "meta"]
    assert modules.enabled() & ALL == {"preventiva", "travel"}
    from apps.core.control import copy_status
    assert copy_status()["active_features"] == ["lab_mail", "preventiva", "quote_followups", "travel", "waitlist"]
    for name in ("people:lead_board", "people:lead_list", "people:lead_create", "marketing:campaigns", "marketing:meta"):
        assert off_by_clinic(owner.get(reverse(name))), name
    assert not {"leads", "campaigns"} & menu(owner) and "quotations" in menu(owner)

    # switching one that needs Leads on brings Leads; the third one stays as the Owner left it
    assert press(owner, "preventiva", "travel", "meta") == {"go_off": [], "go_on": ["leads", "meta"], "stay_off": []}
    assert modules.enabled() & ALL == {"preventiva", "travel", "leads", "meta"}
    # Leads off and Campaigns on in one go: Leads off wins and the page says why Campaigns stays off
    assert press(owner, "campaigns", "preventiva", "travel")["stay_off"] == ["campaigns"]


def test_only_the_owner_switches(arta, django_user_model):
    admin, staff = as_role(django_user_model, "a", is_staff=True), as_role(django_user_model, "s")
    for client in (admin, staff):
        assert client.get(URL).status_code == 404
        assert client.post(URL, {"on": [], "token": modules.token(), "confirm": "1"}).status_code == 404
    assert not ClinicModules.objects.exists()
    choose(*(ALL - {"preventiva", "leads"}))
    for client in (admin, staff):  # the switch holds for every role, before the role is asked
        assert off_by_clinic(client.get(reverse("quotations:list")))
        assert off_by_clinic(client.post(reverse("quotations:create", args=[arta.pk])))
        assert off_by_clinic(client.get(reverse("people:lead_board")))


def test_a_page_opened_before_another_change_saves_nothing(owner):
    old = owner.get(URL).context["token"]
    choose("leads")
    for extra in ({}, {"confirm": "1"}):
        answer = owner.post(URL, {"on": list(ALL), "token": old, **extra}, follow=True)
        assert "The features changed meanwhile" in answer.content.decode()
    assert modules.enabled() & ALL == {"leads"}
    seen = modules.token()  # the package changes between the review and Save
    plan("pro")
    with pytest.raises(ValidationError):
        modules.save_choice(ALL, seen)
    assert modules.enabled() & ALL == {"leads"}
    seen = modules.token()  # the same press twice is saved once, without a warning
    first, again = modules.save_choice(ALL, seen), modules.save_choice(ALL, seen)
    assert first.version == again.version


def test_the_package_limits_and_never_changes_the_owners_choice(owner):
    plan("klinika", preventiva=True)
    page = owner.get(URL)
    assert [r["key"] for r in page.context["rows"] if r["allowed"] and r["key"] in ALL] == ["preventiva"]
    choose("preventiva", "leads", "meta")  # a made-up request cannot open what the package does not include
    assert modules.enabled() - set(modules.OWN) == {"preventiva"} and ClinicModules.objects.get().off == []
    assert blocked(owner.get(reverse("people:lead_board")))  # "not in this clinic's plan", not "switched off"
    choose()
    assert off_by_clinic(owner.get(reverse("quotations:list")))

    plan("pro")  # upgrade: new ones are on, the Owner's choice stays
    assert modules.enabled() & ALL == ALL - {"preventiva"}
    choose("campaigns", "leads")
    plan("klinika")
    assert not modules.enabled() & ALL
    package = ClinicPackage.objects.get()
    assert (package.plan, package.module_overrides) == ("klinika", {})  # the choice never reaches the package
    plan("pro")
    assert modules.enabled() & ALL == {"campaigns", "leads"}  # down and up: as the Owner left it


def test_leads_off_still_holds_campaigns_when_a_bigger_package_comes():
    plan("klinika", leads=True)
    choose()
    plan("pro")
    assert modules.enabled() & ALL == {"preventiva", "travel"}  # never Campaigns or Meta without Leads
    assert modules.refusal("meta") == modules.SWITCHED_OFF


def test_off_and_on_again_with_history(owner, arta):
    from apps.finance import services as finance

    for _n in range(2):
        owner.post(reverse("quotations:create", args=[arta.pk]))
    old, draft = [q.versions.get() for q in arta.quotations.order_by("pk")]
    sent(old)
    lea = Person.objects.create(first_name="Lea", last_name="Vetem")
    lead = Lead.objects.create(person=lea, stage=Lead.Stage.INTERESTED)
    arta_lead = Lead.objects.create(person=arta, converted_at=timezone.now())
    Payment.objects.create(person=arta, amount=Decimal("300"), currency="EUR")
    Expense.objects.create(person=arta, category="flight", amount=Decimal("90"), currency="EUR")
    call = FollowUp.objects.create(person=lea, kind="call", due_on=timezone.localdate(), time="10:00", reason="Thirr")

    def money():
        return finance.export_csv(None, None), finance.money(arta)["paid"], finance.summary(arta)

    before, rows = money(), [m.objects.count() for m in (Person, Lead, Expense, Payment, FollowUp)]
    choose()
    assert money() == before and [m.objects.count() for m in (Person, Lead, Expense, Payment, FollowUp)] == rows
    assert owner.get(reverse("quotations:pdf", args=[old.pk])).status_code == 200  # sent: a document in the file
    assert off_by_clinic(owner.get(reverse("quotations:pdf", args=[draft.pk])))
    assert off_by_clinic(owner.get(reverse("people:detail", args=[lea.pk])))
    assert off_by_clinic(owner.get(reverse("people:lead_excel"), {"download": "1"}))
    assert owner.get(reverse("core:data"), {"download": "all"}).status_code == 200  # the Owner's full copy
    for tab in ("overview", "visits", "money", "documents", "details"):
        assert owner.get(reverse("people:detail", args=[arta.pk]), {"tab": tab}).status_code == 200, tab
    for name in ("clinic:home", "people:patient_list", "finance:overview", "core:settings", "core:home", "visits:calendar",
                 "people:coming_up", "catalogue:services", "catalogue:texts", "core:system_check"):
        page = owner.get(reverse(name))
        assert page.status_code == 200 and "Vetem" not in page.content.decode(), name
    assert "Vetem" not in owner.get(reverse("people:search"), {"q": "Lea"}).content.decode()

    choose(*ALL)
    lead.refresh_from_db(), arta_lead.refresh_from_db(), call.refresh_from_db()
    assert lead.stage == Lead.Stage.INTERESTED and call.status == "open" and money() == before
    assert owner.get(reverse("quotations:version", args=[draft.pk])).status_code == 200
    assert owner.get(reverse("people:detail", args=[lea.pk])).status_code == 200
    assert "Vetem" in owner.get(reverse("core:home")).content.decode()


def test_side_doors_into_a_feature_that_is_off(owner, arta):
    """Found in this step: these reached a feature without its own page."""
    from apps.visits.forms import VisitForm
    from apps.visits.models import Visit
    from apps.visits.services import calendar_week

    today = timezone.localdate()
    Expense.objects.create(person=arta, category="transfer", amount=Decimal("25"), currency="EUR", starts_at=timezone.now())
    FollowUp.objects.create(person=arta, kind="call", due_on=today, time="10:00", reason="Kontroll")

    def kinds():
        week = calendar_week(today - timedelta(days=today.weekday()))
        return {i["kind"] for day in week for i in day["items"]}

    owner.post(reverse("quotations:create", args=[arta.pk]))
    sent(version := arta.quotations.get().versions.get())
    type(version).objects.filter(pk=version.pk).update(status="sent")
    assert {"pickup", "call"} <= kinds()
    choose()
    assert kinds() == {"call"}  # a patient's call is core work, the pickup is Travel
    assert off_by_clinic(owner.post(reverse("people:remove_as_patient", args=[arta.pk])))  # would hide the patient
    assert Person.objects.get(pk=arta.pk).is_patient
    new = reverse("finance:expense_create", args=[arta.pk])
    assert off_by_clinic(owner.get(new, {"category": "flight"})) and off_by_clinic(owner.get(new, {"category": "lead"}))
    assert owner.get(new).status_code == 200
    owner.post(new, {"category": "hotel", "amount": "50", "currency": "EUR", "date": today.isoformat()})
    assert not Expense.objects.filter(category="hotel").exists()
    assert off_by_clinic(owner.get(reverse("catalogue:packages"))) and off_by_clinic(owner.get(reverse("catalogue:package_new")))
    # a booked visit can be changed without a preventiv, and no new one can be linked to it
    visit = Visit.objects.create(person=arta, number=3, status="booked", date=today)
    assert 'id="preventiv"' not in owner.get(reverse("visits:edit", args=[visit.pk])).content.decode()
    data = {"number": "3", "status": "booked", "date": today.isoformat(), "currency": "EUR", "discount": "0"}
    form = VisitForm(data, instance=visit, person=arta)
    assert form.is_valid(), form.errors
    assert not VisitForm({**data, "quotation_version": version.pk}, instance=visit, person=arta).is_valid()


def test_queued_jobs_check_the_switch_when_they_run(monkeypatch):
    from apps.marketing import services as meta
    from apps.marketing import tasks as meta_tasks
    from apps.quotations import services as quotes
    from apps.quotations import tasks as quote_tasks

    calls = []
    for module, name in ((meta, "sync_leads"), (meta, "sync_spend"), (meta, "import_everything"), (quotes, "expire_overdue")):
        monkeypatch.setattr(module, name, lambda name=name: calls.append(name) or 0)
    queued = [meta_tasks.sync_leads, meta_tasks.sync_spend, meta_tasks.import_everything, quote_tasks.expire_preventivs]
    choose()
    assert [job() for job in queued] == [0, 0, 0, 0] and calls == []
    choose(*ALL)
    assert calls == []  # switching on starts nothing by itself
    for job in queued:
        job()
    assert calls == ["sync_leads", "sync_spend", "import_everything", "expire_overdue"]


def test_meta_switched_off_in_the_middle_of_a_run_stops_at_the_next_form(monkeypatch):
    from apps.core.secrets import encrypt
    from apps.marketing import services as meta
    from apps.marketing.models import MetaConnection, MetaForm

    MetaConnection.objects.create(pk=1, token_encrypted=encrypt("synthetic"), page_id="1", page_name="Prova")
    for n in ("10", "11"):
        MetaForm.objects.create(form_id=n, name=n, page_id="1")
    asked = []

    def get_all(path, *args, **kwargs):
        asked.append(path)
        choose("leads", "campaigns")  # the Owner switches Meta off while the first form is being read
        return [{"id": f"lead-{path}", "created_time": timezone.now().astimezone(dt_timezone.utc).strftime("%Y-%m-%dT%H:%M:%S+0000"),
                 "field_data": [{"name": "full_name", "values": ["Synthetic Lead"]}]}]

    monkeypatch.setattr(meta.meta, "get_all", get_all)
    monkeypatch.setattr(meta, "_page_token", lambda *a: "synthetic")
    run = meta.sync_leads()
    assert run.ok and len(asked) == 1 and Lead.objects.count() == 1


def test_a_meta_lead_from_the_clinics_own_gap_is_flagged_once():
    from apps.marketing.services import import_lead

    choose("preventiva", "leads", "campaigns", "travel")
    assert set(ClinicModules.objects.get().module_changes) == {"meta"}
    choose(*ALL)
    change = ClinicModules.objects.get().module_changes["meta"]
    assert change["off_at"] <= change["on_at"]
    now = timezone.now()
    ClinicModules.objects.filter(pk=1).update(module_changes={"meta": {
        "off_at": (now - timedelta(days=3)).isoformat(), "on_at": (now - timedelta(hours=1)).isoformat()}})

    def lead(meta_id, when):
        return import_lead({"id": meta_id, "created_time": when.astimezone(dt_timezone.utc).strftime("%Y-%m-%dT%H:%M:%S+0000"),
                            "field_data": [{"name": "full_name", "values": [f"Synthetic {meta_id}"]}]})[0]

    gap = lead("8001", now - timedelta(days=2))
    lead("8002", now)
    lead("8001", now - timedelta(days=2))
    assert list(FollowUp.objects.values_list("rule_key", flat=True)) == [f"meta-missed:{gap.pk}"]
    assert isinstance(datetime.fromisoformat(change["on_at"]), datetime)


def test_switching_never_sends_or_changes_messages_and_stop_still_arrives(client, url, original, config):
    """Messages already planned, the message settings and a STOP are the same whatever is switched off or on."""
    from apps.clinic import messaging, providers
    from apps.clinic.models import Message, MessagingSettings

    book(patient("Besa", "+355691110001"), NOW + timedelta(days=3))
    messaging.run(NOW)
    queue, setup, out = list(Message.objects.values()), MessagingSettings.objects.values().get(), len(providers.TEST_SENT)
    for on in ((), ALL, ("leads",), ()):
        choose(*on)
        assert list(Message.objects.values()) == queue and MessagingSettings.objects.values().get() == setup
        messaging.run(NOW)
        assert len(providers.TEST_SENT) == out, on  # nothing is sent again or for the first time
    assert post(client, url, event(original, text={"body": "STOP"})).status_code == 200  # everything is off
    assert "whatsapp" not in messaging.channels(original.person, config)
    choose(*ALL)
    assert "whatsapp" not in messaging.channels(original.person, config)  # on again: the STOP holds

    MessagingSettings.objects.update(active=False)  # messages switched off stay off
    choose(), choose(*ALL)
    book(patient("Cen", "+355691110002"), NOW + timedelta(days=3))
    messaging.run(NOW)
    assert not MessagingSettings.objects.get().active and len(providers.TEST_SENT) == out


def test_waiting_quote_reminders_rest_while_quotations_are_off(quote, client):
    from apps.clinic import providers, quote_queue
    from apps.clinic.models import QuoteTask

    inbox, before = reverse("clinic:quote_queue"), list(QuoteTask.objects.order_by("pk").values())
    assert len(before) == 2 and client.get(inbox).status_code == 200
    choose("leads")
    quote_queue.refresh()  # the job every 5 minutes
    assert client.get(inbox).status_code == 403  # A3: follow-ups go off with Quotations
    assert client.post(reverse("clinic:quote_action", args=[before[0]["id"]]), {"action": "claim", "revision": 0}).status_code == 403
    choose(*ALL)
    quote_queue.refresh()
    assert client.get(inbox).status_code == 200
    assert list(QuoteTask.objects.order_by("pk").values()) == before and not providers.TEST_SENT


def test_the_change_is_in_the_history_with_who_made_it(owner):
    press(owner, *(ALL - {"travel"}))
    log = AuditLog.objects.filter(content_type__model="clinicmodules").get()  # one entry, not the empty row too
    assert log.user_label == "owner" and log.changes["off"] == [[], ["travel"]]


def test_setup_offers_it_once_and_never_brings_the_box_back(owner):
    def step():
        setup = owner.get(reverse("core:settings")).context["setup"]
        return next(s for s in setup["steps"] if s["url"] == URL), setup["left"]

    first, left = step()
    assert not first["done"]
    assert owner.post(URL, {"on": own(ALL), "token": owner.get(URL).context["token"]}).status_code == 302  # all stay on
    done, still_left = step()
    assert done["done"] and still_left == left and modules.enabled() >= ALL


def test_settings_follow_the_switches(owner):
    plan("pro")
    page = owner.get(reverse("core:settings"))
    assert "Switched off by the clinic" not in page.content.decode() and 'id="warranty"' in page.content.decode()
    assert len(page.context["kartela_plan"]["modules"]) == len(ALL)  # what the package includes, analytics not shown
    choose("travel")
    page = owner.get(reverse("core:settings"))
    text = unescape(page.content.decode())
    assert "Switched off by the clinic: Quotations, Leads, Campaigns, Meta" in text
    assert 'id="warranty"' not in text and 'name="lead_stale_days"' not in text and reverse("marketing:meta") not in text
    choose("leads", "travel")
    ClinicSettings.objects.update_or_create(pk=1, defaults={"international_part": False})
    assert "hidden from the menu" in owner.get(URL).content.decode()
