# F1a: the currency a clinic sees its approximate combined total in. Adds one field with a default. Back: 0024.

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0024_p2f_delivery_trial_setup"),
    ]

    operations = [
        migrations.AddField(
            model_name="clinicsettings",
            name="display_currency",
            field=models.CharField(
                choices=[("EUR", "EUR (€)"), ("ALL", "ALL (lek)"), ("USD", "USD ($)")], default="EUR",
                help_text="Balances stay apart per currency; this only adds an approximate total, when every rate is known.",
                max_length=3, verbose_name="approximate total shown in"),
        ),
    ]
