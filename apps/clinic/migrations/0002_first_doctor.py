"""The clinic's doctor seen on the DentalSoft receipt (owner's photos, 2026-12-09); more are added in Settings → Doctors."""

from django.db import migrations


def add(apps, schema_editor):
    apps.get_model("clinic", "Doctor").objects.get_or_create(name="Gelda Lilo")


class Migration(migrations.Migration):
    dependencies = [("clinic", "0001_initial")]
    operations = [migrations.RunPython(migrations.RunPython.noop, migrations.RunPython.noop)]  # KT2: DREAM's own data, `seed_dream` (add)
