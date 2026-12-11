"""Two more doctors named by the owner (2026-12-10). Safe if they were already added in Settings → Doctors."""

from django.db import migrations

NAMES = ["Eda Jemin", "Bisera Hadroviq"]


def add(apps, schema_editor):
    Doctor = apps.get_model("clinic", "Doctor")
    for name in NAMES:
        Doctor.objects.get_or_create(name=name)


class Migration(migrations.Migration):
    dependencies = [("clinic", "0002_first_doctor")]
    operations = [migrations.RunPython(migrations.RunPython.noop, migrations.RunPython.noop)]  # KT2: DREAM's own data, `seed_dream` (add)
