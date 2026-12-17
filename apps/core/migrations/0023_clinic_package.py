# P2b: the package as received on a clinic's copy, and the operator's record of the clinic's acknowledgement.
# Only adds a table and two fields: Subscription (paid-until) and its history are not touched.

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0022_requested_package"),
    ]

    operations = [
        migrations.CreateModel(
            name="ClinicPackage",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("plan", models.CharField(blank=True, choices=[("klinika", "Klinika"), ("pro", "Pro")], max_length=10)),
                ("config_version", models.PositiveIntegerField(default=0)),
                ("module_overrides", models.JSONField(blank=True, default=dict)),
                ("monthly_price_eur", models.DecimalField(blank=True, decimal_places=2, max_digits=8, null=True)),
                ("received_at", models.DateTimeField(blank=True, null=True)),
            ],
            options={
                "verbose_name": "Kartela package",
            },
        ),
        migrations.AddField(
            model_name="managedclinic",
            name="acknowledged_version",
            field=models.PositiveIntegerField(default=0),
        ),
        migrations.AddField(
            model_name="managedclinic",
            name="acknowledged_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
    ]
