"""A "Warranty" text, in English and Italian, closes every preventiv together with "Materials and quality".
The wording is a starting point: the clinic edits it in Settings → Preventiv texts."""

from django.db import migrations, models

EN = ("Treatments carried out at the clinic are covered by the clinic's warranty. The conditions for each treatment "
      "(duration and what is covered) are explained at the visit and confirmed in writing, together with the "
      "check-ups needed to keep it valid.")
IT = ("I trattamenti eseguiti in clinica sono coperti dalla garanzia della clinica. Le condizioni per ogni trattamento "
      "(durata e cosa copre) vengono spiegate durante la visita e confermate per iscritto, insieme ai controlli "
      "necessari per mantenerla valida.")


def add(apps, schema_editor):
    TextBlock = apps.get_model("catalogue", "TextBlock")
    if not TextBlock.objects.filter(kind="warranty").exists():
        TextBlock.objects.create(kind="warranty", title_en="Warranty", title_it="Garanzia", body_en=EN, body_it=IT,
                                 default_on=True, order=99)
    TextBlock.objects.filter(kind="materials").update(default_on=True)


class Migration(migrations.Migration):
    dependencies = [("catalogue", "0004_link_visit_texts")]

    operations = [
        migrations.AlterField(
            model_name="textblock", name="kind",
            field=models.CharField(choices=[("included", "Included services"), ("payment", "Payment"), ("clinical", "Clinical phases"),
                                            ("materials", "Materials and quality"), ("warranty", "Warranty"), ("diagnostics", "Diagnostics"),
                                            ("note", "Clinical note"), ("other", "Other")],
                                   default="other", max_length=15, verbose_name="kind"),
        ),
        migrations.RunPython(migrations.RunPython.noop, migrations.RunPython.noop)  # KT2: DREAM's own data, `seed_dream` (add),
    ]
