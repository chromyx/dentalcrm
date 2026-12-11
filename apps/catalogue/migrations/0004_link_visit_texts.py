"""The clinic's 'First visit' / 'Second visit' texts become the default visit descriptions (feedback 2026-10-25),
and PDFs show whole euros, like the clinic's preventivs."""

from django.db import migrations

VISIT_TEXTS = {"First visit – implant phase": 1, "Second visit – prosthetic phase": 2}


def forwards(apps, schema_editor):
    TextBlock = apps.get_model("catalogue", "TextBlock")
    for title, visit in VISIT_TEXTS.items():
        TextBlock.objects.filter(title_en=title, visit_no__isnull=True).update(visit_no=visit)
    ClinicSettings = apps.get_model("core", "ClinicSettings")
    ClinicSettings.objects.update(pdf_show_cents=False)


class Migration(migrations.Migration):
    dependencies = [("catalogue", "0003_visit_sections"), ("core", "0005_visit_sections")]

    operations = [migrations.RunPython(migrations.RunPython.noop, migrations.RunPython.noop)]  # KT2: DREAM's own data, `seed_dream` (forwards)
