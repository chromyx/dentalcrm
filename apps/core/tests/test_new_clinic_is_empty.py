"""A copy made for another clinic starts without DREAM's name, doctors, campaigns or warranty; DREAM and any copy in
use keep everything (staging rehearsal, 2026-12-16)."""

from importlib import import_module

import pytest
from django.apps import apps

from apps.clinic.models import Doctor
from apps.core.models import ClinicSettings
from apps.marketing.models import CampaignGroup
from apps.people.models import Person

pytestmark = pytest.mark.django_db
clear = import_module("apps.core.migrations.0029_a_new_clinic_starts_empty").clear


def dreams():
    return Doctor.objects.filter(name="Gelda Lilo").exists(), CampaignGroup.objects.filter(name__startswith="Dream").exists()


def test_a_new_clinic_starts_empty(settings):
    settings.OTHER_CLINIC = True
    assert dreams() == (True, True)  # what the older migrations leave
    clear(apps, None)
    assert dreams() == (False, False) and not Doctor.objects.exists()
    clinic = ClinicSettings.get()
    assert clinic.name == "Klinika" and not clinic.warranty_pdf


def test_the_warranty_in_dreams_name_is_never_given_to_another_clinic(settings):
    ClinicSettings.objects.all().delete()
    settings.OTHER_CLINIC = True
    assert not ClinicSettings.get().warranty_pdf
    ClinicSettings.objects.all().delete()
    settings.OTHER_CLINIC = False
    assert ClinicSettings.get().warranty_pdf


@pytest.mark.parametrize("case", ["dream", "in use", "doctor added", "named"])
def test_dream_and_a_copy_in_use_keep_everything(settings, case):
    settings.OTHER_CLINIC = case != "dream"
    if case == "in use":
        Person.objects.create(first_name="Arta", archived_at=None)
    elif case == "doctor added":
        Doctor.objects.create(name="Dr. Tjetër")
    elif case == "named":
        c = ClinicSettings.get()
        c.name = "Smile"
        c.save()
    clear(apps, None)
    assert dreams() == (True, True)
