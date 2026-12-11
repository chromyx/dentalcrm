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
        FRESH.update(snapshot())
        seed_dream()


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
