"""KT4a spike: two clinics side by side in one database (run with --ds=config.settings.spike).

The session setup (conftest.py) made two clinics: "main" on testserver (where the whole suite runs) and "smile" on
smile.localhost.
"""
import pytest
from django.conf import settings
from django.core.files.base import ContentFile
from django.db import connection
from django.urls import reverse

pytestmark = [pytest.mark.skipif(not getattr(settings, "TENANT_MODEL", None), reason="KT4a spike settings only"),
              pytest.mark.django_db]


@pytest.fixture
def back_to_main():
    yield
    from apps.tenancy.models import Clinic

    connection.set_tenant(Clinic.objects.get(schema_name="main"))


def test_patients_never_cross_clinics(admin_client, back_to_main):
    from django_tenants.utils import schema_context

    from apps.people.models import Person

    p = Person.objects.create(first_name="Only", last_name="InMain")
    with schema_context("smile"):
        assert not Person.objects.filter(last_name="InMain").exists()
    assert "InMain" in admin_client.get(reverse("people:detail", args=[p.pk])).content.decode()


def test_a_login_does_not_open_another_clinic(admin_client, back_to_main):
    """The session lives in the clinic's own schema: the same cookie on another clinic's address finds nothing."""
    assert admin_client.get(reverse("people:patient_list")).status_code == 200
    other = admin_client.get(reverse("people:patient_list"), HTTP_HOST="smile.localhost")
    assert other.status_code == 302 and "/login/" in other["Location"]


@pytest.mark.xfail(strict=True, reason="KT4 finding: the 'not found' page reads clinic settings, which the platform "
                   "part does not have; unknown addresses need their own plain page")
def test_an_unknown_address_opens_nothing(client):
    assert client.get("/", HTTP_HOST="nobody.localhost").status_code == 404


def test_each_clinic_keeps_its_files_apart(back_to_main):
    from django_tenants.utils import schema_context

    from apps.core.storage import private_storage

    name = private_storage().save("spike/a.txt", ContentFile(b"main"))
    main_path = private_storage().path(name)
    with schema_context("smile"):
        smile_path = private_storage().path(name)
        assert not private_storage().exists(name)
    assert "/clinics/main/" in main_path and "/clinics/smile/" in smile_path


def test_background_jobs_run_inside_the_clinic_that_sent_them(back_to_main):
    """tenant-schemas-celery stamps the sending clinic on each job; the worker switches to that clinic's schema before
    running it (simulated here: the job arrives with smile's stamp while this connection is on main)."""
    from django_tenants.utils import schema_context
    from tenant_schemas_celery.app import CeleryApp
    from tenant_schemas_celery.task import headers_with_schema

    from apps.people.models import Person

    app = CeleryApp("spike", set_as_current=False)

    @app.task
    def count_people():
        return connection.schema_name, Person.objects.count()

    Person.objects.create(first_name="A", last_name="B")
    with schema_context("smile"):
        stamp = headers_with_schema({})
    assert stamp == {"_schema_name": "smile"}
    assert connection.schema_name == "main"
    assert count_people.apply(headers=stamp).get() == ("smile", 0)
    assert connection.schema_name == "main"  # back to where it was afterwards
