"""Uploads saved one folder too deep (under the bucket's own name) are put back where the CRM reads them."""

import pytest
from django.core.files.base import ContentFile
from django.core.management import call_command

from apps.people.models import Person

pytestmark = pytest.mark.django_db


def test_misplaced_uploads_are_put_back(monkeypatch):
    storage = Person._meta.get_field("photo").storage
    saved = storage.save("ddc-private/people/repair-test.jpg", ContentFile(b"photo"))
    Person.objects.create(first_name="A", photo="people/repair-test.jpg")
    monkeypatch.setattr(storage, "bucket_name", "ddc-private", raising=False)
    call_command("repair_file_paths")  # only reports
    assert not storage.exists("people/repair-test.jpg")
    call_command("repair_file_paths", "--apply")
    assert storage.exists("people/repair-test.jpg")
    storage.delete("people/repair-test.jpg")
    storage.delete(saved)


def test_missing_logo_never_breaks_a_pdf_or_the_login_page(client):
    from apps.core.models import ClinicSettings
    from apps.quotations.pdf import _logo_data_uri

    clinic = ClinicSettings.get()
    clinic.logo = "branding/gone.png"
    clinic.save()
    assert _logo_data_uri(clinic) == ""
    assert client.get("/settings/logo/").status_code in (404, 302)
    assert client.get("/accounts/login/").status_code == 200
