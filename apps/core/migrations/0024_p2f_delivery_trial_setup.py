# P2f: automatic package delivery, trial dates, clinics made from the panel, module on/off moments.
# Only adds fields with defaults or empty values: nothing existing changes. Back: `migrate core 0023`.

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0023_clinic_package"),
    ]

    operations = [
        migrations.AddField(
            model_name="subscription",
            name="trial_until",
            field=models.DateField(blank=True, null=True, verbose_name="trial until"),
        ),
        migrations.AddField(
            model_name="clinicpackage",
            name="module_changes",
            field=models.JSONField(blank=True, default=dict),
        ),
        migrations.AddField(
            model_name="managedclinic",
            name="package_requested_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="managedclinic",
            name="last_sync_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="managedclinic",
            name="last_sync_error",
            field=models.CharField(blank=True, max_length=300),
        ),
        migrations.AddField(
            model_name="managedclinic",
            name="sync_attempts",
            field=models.PositiveIntegerField(default=0),
        ),
        migrations.AddField(
            model_name="managedclinic",
            name="slug",
            field=models.SlugField(blank=True, null=True, unique=True),
        ),
        migrations.AddField(
            model_name="managedclinic",
            name="trial_until",
            field=models.DateField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="managedclinic",
            name="trial_pending",
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name="managedclinic",
            name="language",
            field=models.CharField(blank=True, max_length=5),
        ),
        migrations.AddField(
            model_name="managedclinic",
            name="currency",
            field=models.CharField(blank=True, max_length=3),
        ),
        migrations.AddField(
            model_name="managedclinic",
            name="admin_username",
            field=models.CharField(blank=True, max_length=150),
        ),
        migrations.AddField(
            model_name="managedclinic",
            name="admin_email",
            field=models.EmailField(blank=True, max_length=254),
        ),
        migrations.AddField(
            model_name="managedclinic",
            name="contact",
            field=models.CharField(blank=True, max_length=200),
        ),
    ]
