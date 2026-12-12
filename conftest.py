"""Test-wide setup (KT2).

The test database is built by the migrations, which since KT2 give a **new, empty clinic**. What that clean start holds
is recorded in `FRESH` (checked by apps/core/tests/test_clean_base.py). The suite then runs as DREAM DENTAL CLINIC, the
clinic its tests were written for: `seed_dream` adds DREAM's settings, doctors, price list, texts and Meta groups once
for the whole session (each test's changes are rolled back as usual).
"""

import pytest

FRESH = {}


def snapshot():
    from apps.catalogue.models import Service, ServiceCategory as Category, TextBlock
    from apps.clinic.models import Doctor
    from apps.core.models import ClinicSettings
    from apps.marketing.models import CampaignGroup
    from apps.people.models import LeadSource

    return {
        "clinic_rows": ClinicSettings.objects.count(),
        "doctors": list(Doctor.objects.values_list("name", flat=True)),
        "services": Service.objects.count(), "categories": Category.objects.count(),
        "texts": list(TextBlock.objects.values_list("title_en", flat=True)),
        "campaign_groups": list(CampaignGroup.objects.values_list("name", flat=True)),
        "lead_sources": LeadSource.objects.count(),
    }


@pytest.fixture(scope="session")
def django_db_setup(django_db_setup, django_db_blocker):
    from apps.core.management.commands.seed_dream import seed_dream

    with django_db_blocker.unblock():
        from django.conf import settings

        if getattr(settings, "TENANT_MODEL", None):  # KT4a spike: the suite runs inside one clinic's schema
            from django.db import connection

            from apps.tenancy.models import Clinic, Domain

            Clinic.objects.create(schema_name="public", name="Platform")
            other = Clinic.objects.create(schema_name="smile", name="Smile")
            Domain.objects.create(domain="smile.localhost", tenant=other, is_primary=True)
            main = Clinic.objects.create(schema_name="main", name="Main")
            Domain.objects.create(domain="testserver", tenant=main, is_primary=True)
            connection.set_tenant(main)
        FRESH.update(snapshot())
        seed_dream()


@pytest.fixture(autouse=True)
def _in_main_clinic(request):
    """KT4a spike: every test starts inside the main clinic (a request to an unknown address leaves the connection on
    the platform's public schema)."""
    from django.conf import settings

    if getattr(settings, "TENANT_MODEL", None) and ("db" in request.fixturenames or request.node.get_closest_marker("django_db")):
        from django.db import connection

        from apps.tenancy.models import Clinic

        request.getfixturevalue("db") if "transactional_db" not in request.fixturenames else None
        connection.set_tenant(Clinic.objects.get(schema_name="main"))
    yield


@pytest.fixture
def fresh_clinic(db):
    """A brand-new clinic inside this test (rolled back after it): DREAM's session setup taken away."""
    from apps.catalogue.models import Service, ServiceCategory, TextBlock
    from apps.clinic.models import Doctor
    from apps.core.models import ClinicSettings
    from apps.marketing.models import CampaignGroup

    for model in (Service, ServiceCategory, TextBlock, Doctor, CampaignGroup, ClinicSettings):
        getattr(model, "all_objects", model.objects).all().delete()
    return ClinicSettings.get()
