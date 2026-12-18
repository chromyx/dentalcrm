"""The window that tells a paused clinic how to pay Kartela by bank transfer (owner, 2026-12-18)."""

from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.core.models import ClinicPackage, Subscription

pytestmark = pytest.mark.django_db
IBAN = "AL47 2121 1009 0000 0002 3569 8741"


@pytest.fixture(autouse=True)
def clean(settings):
    settings.PAID_UNTIL, settings.PAID_GRACE_DAYS = None, 14
    settings.KARTELA_BANK = {"payee": "Kartela Test", "iban": IBAN, "bank": "Test Bank"}
    ClinicPackage.objects.update_or_create(pk=1, defaults={"plan": "pro", "config_version": 1, "monthly_price_eur": None})


def page(client, user):
    client.force_login(user)
    return client.get(reverse("people:patient_list")).content.decode()


def test_a_paused_copy_opens_the_bank_transfer_window(client, django_user_model):
    Subscription.objects.create(paid_until=timezone.localdate() - timedelta(days=30))
    owner = page(client, django_user_model.objects.create_superuser("owner", password="x" * 12))
    assert 'id="pay-window"' in owner and 'id="pay-window" role="dialog" aria-modal="true" aria-labelledby="pay-window-title">' in owner
    assert IBAN in owner and "Test Bank" in owner and "€79" in owner and "wa.me/" in owner
    staff = page(client, django_user_model.objects.create_user("desk"))
    assert IBAN in staff and "€79" not in staff  # reception sees where to pay, not the price


def test_after_the_end_date_the_window_waits_behind_how_to_pay(client, django_user_model):
    Subscription.objects.create(paid_until=timezone.localdate() - timedelta(days=1))  # grace: still saving
    html = page(client, django_user_model.objects.create_superuser("owner", password="x" * 12))
    assert 'aria-labelledby="pay-window-title" hidden>' in html and IBAN in html
    Subscription.objects.update(paid_until=timezone.localdate() + timedelta(days=60))
    assert "pay-window" not in page(client, django_user_model.objects.get(username="owner"))


def test_without_an_iban_it_asks_on_whatsapp(client, django_user_model, settings):
    settings.KARTELA_BANK = {"payee": "Kartela Test", "iban": "", "bank": ""}
    Subscription.objects.create(paid_until=timezone.localdate() - timedelta(days=30))
    html = page(client, django_user_model.objects.create_superuser("owner", password="x" * 12))
    assert "Ask Kartela for the bank details on WhatsApp." in html and "IBAN" not in html and "wa.me/" in html
