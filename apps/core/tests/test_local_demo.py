"""3.4: the demo site's made-up local clinic, rebuilt each night, never on a live clinic."""

import pytest
from django.core.management import CommandError, call_command
from django.test import override_settings

from apps.clinic.models import Receipt
from apps.people.models import Person

pytestmark = pytest.mark.django_db


@override_settings(DEMO_PASSWORD="demo-only-pass-1")
def test_demo_fills_resets_and_makes_the_demo_login(django_user_model):
    call_command("load_local_demo")
    patients = Person.all_objects.filter(is_sample=True)
    assert patients.count() == 24 and Receipt.objects.count() == 24
    assert all(r.visit.is_sample for r in Receipt.objects.select_related("visit"))
    with pytest.raises(CommandError):
        call_command("load_local_demo")  # already there: only --reset fills again
    call_command("load_local_demo", "--reset")
    assert Person.all_objects.filter(is_sample=True).count() == 24 and Receipt.objects.count() == 24
    demo = django_user_model.objects.get(username="demo")
    assert demo.is_staff and not demo.is_superuser and demo.check_password("demo-only-pass-1")


@override_settings(SETTINGS_MODULE="config.settings.prod", DEMO_SITE=False)
def test_never_on_a_live_clinic():
    with pytest.raises(CommandError):
        call_command("load_local_demo")
