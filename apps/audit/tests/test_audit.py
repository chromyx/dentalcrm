from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.core.management import CommandError, call_command
from django.urls import reverse

from apps.audit.models import AuditLog
from apps.core.models import ClinicSettings, ExchangeRate
from apps.testapp.models import Thing, ThingNote

pytestmark = pytest.mark.django_db


@pytest.fixture
def admin(django_user_model):
    return django_user_model.objects.create_user("clinic", password="x" * 12, is_staff=True, is_superuser=True)


@pytest.fixture
def logged_in(client, admin):
    client.force_login(admin)
    return client


def last(**filters):
    return AuditLog.objects.filter(**filters).first()


class TestAutomaticRecording:
    def test_create_update_delete_are_recorded_with_values(self):
        rate = ExchangeRate.objects.create(all_per_eur=Decimal("98.5"))
        log = last(action="create")
        assert log.object_repr == "1 EUR = 98.5 ALL"
        assert log.changes["all_per_eur"] == [None, "98.5000"]
        assert log.user_label == "system"  # no request: background or shell

        clinic = ClinicSettings.get()
        clinic.phone = "+355 69 1"
        clinic.save()
        log = last(action="update")
        assert log.changes == {"phone": ["", "+355 69 1"]}

    def test_saving_without_changes_records_nothing(self):
        clinic = ClinicSettings.get()
        before = AuditLog.objects.count()
        clinic.save()
        assert AuditLog.objects.count() == before

    def test_changes_made_through_the_app_record_the_logged_in_account(self, logged_in, admin):
        logged_in.post("/settings/", {"section": "rate", "all_per_eur": "97"})
        log = last(action="create", object_id=str(ExchangeRate.objects.get().pk))
        assert log.user == admin and log.user_label == "clinic"

    def test_passwords_and_secrets_never_reach_the_log(self, admin):
        admin.set_password("another long password")
        admin.save()
        Thing.objects.create(name="x", api_token="super-secret-value")
        dumped = str(list(AuditLog.objects.values_list("changes", flat=True)))
        assert "pbkdf2" not in dumped and "md5$" not in dumped
        assert "super-secret-value" not in dumped
        assert last(action="create", object_repr="x").changes["api_token"] == [None, "••••"]

    def test_login_and_logout_are_recorded(self, client, admin):
        client.post(reverse("accounts:login"), {"username": "clinic", "password": "x" * 12})
        assert last(action="login").user == admin
        client.post(reverse("accounts:logout"))
        assert last(action="logout").user_label == "clinic"

    def test_log_entries_cannot_be_changed_or_deleted(self):
        ExchangeRate.objects.create(all_per_eur=Decimal("98"))
        log = AuditLog.objects.first()
        log.object_repr = "tampered"
        with pytest.raises(ValidationError):
            log.save()
        with pytest.raises(ValidationError):
            log.delete()


class TestArchiving:
    def test_archive_hides_but_keeps_record_and_history(self):
        thing = Thing.objects.create(name="Kept")
        ThingNote.objects.create(thing=thing, text="linked")
        thing.archive()
        assert not Thing.objects.filter(pk=thing.pk).exists()
        assert Thing.all_objects.get(pk=thing.pk).is_archived
        assert ThingNote.objects.get().thing == thing  # related records untouched
        assert last(action="archive").object_repr == "Kept"
        thing.restore()
        assert Thing.objects.filter(pk=thing.pk).exists()
        assert last(action="restore").object_repr == "Kept"
        assert AuditLog.objects.filter(object_repr="Kept").count() == 3

    def test_ordinary_delete_is_refused(self):
        thing = Thing.objects.create(name="Stay")
        with pytest.raises(ValidationError):
            thing.delete()
        assert Thing.objects.filter(pk=thing.pk).exists()


class TestSampleData:
    def test_purge_removes_only_sample_rows_and_logs_it(self):
        real = Thing.objects.create(name="Real patient")
        sample = Thing.objects.create(name="Sample", is_sample=True)
        ThingNote.objects.create(thing=sample, text="s", is_sample=True)  # PROTECT link, resolved by retry order
        with pytest.raises(CommandError):
            call_command("purge_sample_data")  # needs --yes
        call_command("purge_sample_data", "--yes")
        assert list(Thing.all_objects.all()) == [real]
        assert not ThingNote.objects.exists()
        assert last(action="delete").object_repr in {"Sample", "ThingNote object (1)"}

    def test_purge_refuses_when_sample_is_linked_to_real_data(self):
        sample = Thing.objects.create(name="Sample", is_sample=True)
        ThingNote.objects.create(thing=sample, text="real note", is_sample=False)
        with pytest.raises(CommandError):
            call_command("purge_sample_data", "--yes")
        assert Thing.all_objects.filter(pk=sample.pk).exists()  # all-or-nothing


class TestHistoryPage:
    def test_requires_login(self, client):
        assert client.get(reverse("audit:history")).status_code == 302

    def test_lists_and_filters(self, logged_in):
        ExchangeRate.objects.create(all_per_eur=Decimal("98"))
        Thing.objects.create(name="Findme")
        html = logged_in.get(reverse("audit:history")).content.decode()
        assert "Findme" in html and "1 EUR = 98 ALL" in html
        html = logged_in.get(reverse("audit:history"), {"q": "Findme"}).content.decode()
        assert "Findme" in html and "1 EUR = 98 ALL" not in html
        html = logged_in.get(reverse("audit:history"), {"action": "update", "from": "bad-date"}).content.decode()
        assert "Nothing recorded" in html

    def test_paginates(self, logged_in):
        for i in range(60):
            Thing.objects.create(name=f"t{i}")
        response = logged_in.get(reverse("audit:history"), {"page": 2})
        assert response.status_code == 200 and b"Page 2 of" in response.content
