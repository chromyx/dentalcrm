"""A new clinic's copy starts without DREAM's own data (seen in the staging rehearsal of 2026-12-16): older migrations
put DREAM's name, three of its doctors and its two campaign groups into every new database.

Only in a copy made for another clinic (new_clinic gives it KARTELA_CONTROL_KEY) that has never been used: no patient
or lead at all and nothing set up yet. DREAM, and any copy in use, stays as it is."""

from django.conf import settings
from django.db import migrations

DOCTORS = ("Gelda Lilo", "Eda Jemin", "Bisera Hadroviq")
GROUPS = ("Dream Dental Deni", "Dream Dental IT")


def clear(apps, schema_editor):
    if not settings.OTHER_CLINIC or apps.get_model("people", "Person").objects.exists():
        return
    Clinic, Doctor = apps.get_model("core", "ClinicSettings"), apps.get_model("clinic", "Doctor")
    if Clinic.objects.exclude(name="DREAM DENTAL CLINIC").exists() or Doctor.objects.exclude(name__in=DOCTORS).exists():
        return
    Doctor.objects.all().delete()
    apps.get_model("marketing", "CampaignGroup").objects.filter(name__in=GROUPS).delete()
    Clinic.objects.update_or_create(pk=1, defaults={"name": "Klinika"})  # Settings → Getting started asks for the real one


class Migration(migrations.Migration):
    dependencies = [("core", "0028_clinic_last_answer"), ("clinic", "0023_lab_recovery"), ("marketing", "0010_older_forms"),
                    ("people", "0018_n1_messages"), ("visits", "0011_registration_retry"), ("finance", "0020_payment_request_visit")]
    operations = [migrations.RunPython(clear, migrations.RunPython.noop)]
