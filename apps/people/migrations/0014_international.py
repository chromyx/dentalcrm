"""Local or international (owner, 2026-12-11): everyone with a Meta lead is international, everyone else is local."""

from django.db import migrations, models


def fill(apps, schema_editor):
    Person = apps.get_model("people", "Person")
    Lead = apps.get_model("people", "Lead")
    meta = Lead.objects.filter(external_id__startswith="meta:").values("person_id")
    Person.objects.filter(pk__in=meta).update(international=True)  # a migration: nothing for the history to record


class Migration(migrations.Migration):
    dependencies = [("people", "0013_exported_at")]

    operations = [
        migrations.AddField(
            model_name="person",
            name="international",
            field=models.BooleanField(
                db_index=True, default=False, verbose_name="international patient",
                help_text="Comes from abroad (e.g. from a Meta lead). Staff never see international patients."),
        ),
        migrations.RunPython(fill, migrations.RunPython.noop),
    ]
