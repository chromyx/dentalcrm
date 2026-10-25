"""Meta (E2–E3) against a fake Graph API: connecting, importing leads once, duplicates, spend and lead cost."""

from datetime import date, datetime, timezone as dt_tz
from decimal import Decimal

import pytest
from django.urls import reverse

from apps.marketing import meta, services
from apps.marketing.models import AdSpend, MetaConnection, MetaForm, SyncRun
from apps.people.models import Lead, Note, Person

pytestmark = pytest.mark.django_db
D = Decimal
TOKEN = "fake-system-user-token"


def lead_data(n, **extra):
    data = {
        "id": f"9{n:04d}", "created_time": "2026-10-20T09:30:00+0000", "platform": "ig", "form_id": "F1",
        "campaign_id": "C1", "campaign_name": "Implants Italia", "adset_id": "S1", "adset_name": "Bari 35-65",
        "ad_id": "A1", "ad_name": "Video 1",
        "field_data": [{"name": "full_name", "values": [f"mario.rossi{n}"]}, {"name": "phone_number", "values": ["+39 345 123 45" + f"{n:02d}"]},
                       {"name": "email", "values": [f"m{n}@example.com"]}, {"name": "quale_trattamento", "values": ["impianti"]}],
    }
    data.update(extra)
    return data


class FakeGraph:
    """Answers like Meta for the few paths the CRM uses."""

    def __init__(self, leads=(), insights=()):
        self.leads, self.insights, self.calls = list(leads), list(insights), []

    def get(self, path, token, **params):
        self.calls.append((path, params))
        if token not in (TOKEN, "page-token"):
            raise meta.MetaError("Invalid OAuth access token.")
        if path == "me/accounts":
            return {"data": [{"id": "P1", "name": "Dream Dental Clinic"}]}
        if path == "P1":
            return {"access_token": "page-token"}
        if path == "P1/leadgen_forms":
            return {"data": [{"id": "F1", "name": "Implants form IT", "status": "ACTIVE"}]}
        if path == "F1/leads":
            return {"data": self.leads}
        if path.endswith("/insights"):
            return {"data": self.insights}
        raise meta.MetaError(f"unknown path {path}")


@pytest.fixture
def graph(monkeypatch):
    fake = FakeGraph(leads=[lead_data(1), lead_data(2, platform="fb")])
    monkeypatch.setattr(meta, "get", fake.get)
    return fake


@pytest.fixture
def connected(graph):
    services.connect(TOKEN, "1234567")
    services.refresh_forms()
    return MetaConnection.get()


def test_connect_stores_the_key_encrypted_and_finds_page_and_forms(connected):
    assert connected.page_id == "P1" and connected.ad_account_id == "act_1234567"
    assert connected.token == TOKEN and TOKEN not in connected.token_encrypted
    assert list(MetaForm.objects.values_list("name", flat=True)) == ["Implants form IT"]


def test_wrong_key_is_refused(graph):
    with pytest.raises(meta.MetaError):
        services.connect("wrong")
    assert not MetaConnection.get().is_connected


def test_leads_are_imported_once_with_attribution_and_answers(connected, graph):
    run = services.sync_leads()
    assert run.ok and run.count == 2
    lead = Lead.objects.get(external_id="meta:90001")
    assert (lead.campaign_name, lead.adset_name, lead.ad_name, lead.platform, lead.source.name) == (
        "Implants Italia", "Bari 35-65", "Video 1", "ig", "Instagram ad")
    person = lead.person
    assert person.phone == "+393451234501" and person.first_name == "Mario" and person.social_handle == "mario.rossi1"
    assert "Quale trattamento: impianti" in Note.objects.get(person=person).text
    assert services.sync_leads().count == 0  # the second run finds nothing new
    assert Lead.objects.count() == 2


def test_known_phone_joins_the_existing_person(connected, graph):
    existing = Person.objects.create(first_name="Mario", last_name="Rossi", phone="+393451234501")
    services.sync_leads()
    assert Lead.objects.get(external_id="meta:90001").person == existing
    assert Person.objects.filter(phone="+393451234501").count() == 1


def test_a_meta_problem_is_logged_and_shown(connected, graph, monkeypatch):
    def broken(*a, **k):
        raise meta.MetaError("Error validating access token: session has expired")
    monkeypatch.setattr(meta, "get", broken)
    run = services.sync_leads()
    assert not run.ok and "expired" in MetaConnection.get().last_error
    assert SyncRun.objects.filter(ok=False).exists()


def test_spend_sync_and_lead_cost(connected, graph):
    graph.insights = [
        {"campaign_id": "C1", "campaign_name": "Implants Italia", "date_start": "2026-10-19", "spend": "60.00",
         "impressions": "5000", "clicks": "120", "account_currency": "EUR", "actions": [{"action_type": "lead", "value": "2"}]},
        {"campaign_id": "C1", "campaign_name": "Implants Italia", "date_start": "2026-10-20", "spend": "40.00",
         "impressions": "3000", "clicks": "80", "account_currency": "EUR"},
    ]
    services.sync_leads()
    assert services.sync_spend().ok
    services.sync_spend()  # re-reading the same days updates, never duplicates
    assert AdSpend.objects.count() == 2 and AdSpend.objects.get(date=date(2026, 10, 19)).platform_leads == 2
    lead = Lead.objects.get(external_id="meta:90001")
    assert services.lead_cost(lead) == D("50.00")  # €100 that month ÷ 2 leads
    report = services.campaigns(date(2026, 10, 1), date(2026, 10, 31))
    assert report["totals"]["spend"] == D("100.00") and report["totals"]["cost_per_lead"] == D("50.00")


def test_nothing_happens_until_connected(graph):
    assert services.sync_leads() is None and services.sync_spend() is None


def test_pages(client, django_user_model, connected):
    staff = django_user_model.objects.create_user("admin2", password="x" * 12, is_staff=True)
    client.force_login(staff)
    page = client.get(reverse("marketing:meta")).content.decode()
    assert "Dream Dental Clinic" in page and TOKEN not in page
    AdSpend.objects.create(source="manual", campaign_name="Google – implants", spend=D("200"), date=date.today())
    html = client.get(reverse("marketing:campaigns")).content.decode()
    assert "Google – implants" in html
    finances = client.get(reverse("finance:overview")).content.decode()
    assert "Advertising (Meta and others)" in finances


def test_meta_settings_are_for_administrators_only(client, django_user_model):
    client.force_login(django_user_model.objects.create_user("plain", password="x" * 12))
    assert client.get(reverse("marketing:meta")).status_code == 404


def test_a_failing_part_stays_visible_when_another_part_works(connected, graph, monkeypatch):
    original = graph.get

    def forms_refused(path, token, **params):
        if path.endswith("leadgen_forms"):
            raise meta.MetaError("(#200) Requires pages_manage_ads permission to manage the object")
        return original(path, token, **params)
    monkeypatch.setattr(meta, "get", forms_refused)
    services.refresh_forms()
    services.sync_spend()  # works
    assert [r.kind for r in services.problems()] == ["forms"]
    assert "pages_manage_ads" in MetaConnection.get().last_error


def test_changing_only_the_key_keeps_the_ad_account(connected):
    services.connect(TOKEN)
    assert MetaConnection.get().ad_account_id == "act_1234567"
