"""Starting list of lead sources. They live in the database and can be renamed or deactivated later."""

from django.db import migrations

DEFAULTS = [
    "Facebook ad", "Instagram ad", "WhatsApp", "Phone call", "Website",
    "Referral", "Walk-in", "Returning patient", "Other",
]


def add_sources(apps, schema_editor):
    LeadSource = apps.get_model("people", "LeadSource")
    for order, name in enumerate(DEFAULTS):
        LeadSource.objects.get_or_create(name=name, defaults={"order": order})


class Migration(migrations.Migration):
    dependencies = [("people", "0001_initial")]

    operations = [migrations.RunPython(add_sources, migrations.RunPython.noop)]
