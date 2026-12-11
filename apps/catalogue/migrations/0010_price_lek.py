from django.core.validators import MinValueValidator
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("catalogue", "0009_albanian_service_names")]

    operations = [
        migrations.AddField(
            model_name="service",
            name="price_lek",
            field=models.DecimalField(
                blank=True, decimal_places=0, max_digits=10, null=True, validators=[MinValueValidator(0)],
                verbose_name="price in Lek (local patients)",
                help_text="Used in Klinika. Empty: the euro price at the exchange rate in Settings."),
        ),
    ]
