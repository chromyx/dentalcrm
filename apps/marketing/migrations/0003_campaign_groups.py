from django.db import migrations, models


def seed(apps, schema_editor):
    CampaignGroup = apps.get_model("marketing", "CampaignGroup")
    if not CampaignGroup.objects.exists():
        CampaignGroup.objects.create(name="Dream Dental Deni", words="Deni", order=1)
        CampaignGroup.objects.create(name="Dream Dental IT", words="IT", order=2)


class Migration(migrations.Migration):
    dependencies = [("marketing", "0002_import_window")]

    operations = [
        migrations.CreateModel(
            name="CampaignGroup",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=80, verbose_name="name")),
                ("words", models.CharField(help_text="Comma-separated, e.g. Deni or IT", max_length=200, verbose_name="words")),
                ("order", models.PositiveSmallIntegerField(default=0)),
            ],
            options={"ordering": ["order", "name"]},
        ),
        migrations.RunPython(migrations.RunPython.noop, migrations.RunPython.noop)  # KT2: DREAM's own data, `seed_dream` (seed),
    ]
