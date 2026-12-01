"""The made-up demo clinic for the pitch recording (load_pitch_demo)."""

import pytest
from django.core.management import CommandError, call_command
from django.test import override_settings
from django.urls import reverse

from apps.documents.models import Document
from apps.finance.models import Payment
from apps.marketing.models import AdSpend
from apps.people.models import Lead, Person
from apps.quotations.models import Quotation, QuotationVersion
from apps.visits.models import Visit

pytestmark = pytest.mark.django_db


@pytest.fixture
def demo(monkeypatch):
    monkeypatch.setattr("apps.quotations.pdf.store_pdf", lambda version: None)  # 25 real PDFs would slow the suite
    call_command("load_pitch_demo")


def test_a_full_clinic_with_marco_as_todays_new_lead(demo):
    marco = Lead.objects.get(person__first_name="Marco", person__last_name="Rossi")
    assert marco.stage == Lead.Stage.NEW and marco.form_answers
    assert Lead.objects.count() == 45 and not Person.objects.filter(is_sample=False).exists()
    statuses = set(QuotationVersion.objects.values_list("status", flat=True))
    assert {"sent", "accepted", "expired"} <= statuses
    assert Visit.objects.filter(status="done").exists() and Visit.objects.filter(status="booked").exists()
    assert set(Payment.objects.values_list("currency", flat=True)) == {"EUR", "ALL"}
    assert all(p.amount_eur for p in Payment.objects.all())
    assert set(Document.objects.values_list("folder", flat=True)) == {"before", "after", "xray"}
    assert AdSpend.objects.filter(campaign_id="demo-implants").count() == 91


def test_runs_once_and_purge_removes_everything(demo):
    with pytest.raises(CommandError):
        call_command("load_pitch_demo")
    call_command("purge_sample_data", "--yes")
    for model in (Person, Lead, Quotation, Visit, Payment, Document, AdSpend):
        assert not model._base_manager.exists(), model


def test_never_on_the_live_crm():
    with override_settings(SETTINGS_MODULE="config.settings.prod"), pytest.raises(CommandError):
        call_command("load_pitch_demo")
    assert not Person.objects.exists()


def test_every_recorded_page_opens(demo, client, django_user_model):
    client.force_login(django_user_model.objects.create_superuser("owner", password="x" * 12))
    marco = Person.objects.get(first_name="Marco")
    done = Visit.objects.filter(number=2, status="done").first().person
    for url in (reverse("core:home"), reverse("people:lead_board"), reverse("people:patient_list"),
                reverse("finance:overview"), reverse("marketing:campaigns"), reverse("visits:calendar"),
                reverse("people:detail", args=[marco.pk]), reverse("people:detail", args=[done.pk])):
        assert client.get(url).status_code == 200, url
