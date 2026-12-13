"""F1c: how the clinic paid a cost (only "cash" leaves the day's drawer). Additive: every older cost stays empty
(not recorded), so no closed day changes. Back: migrate finance 0011 drops the column."""

from django.db import migrations, models

FIELD = dict(blank=True, max_length=10, verbose_name="paid with",
             choices=[("cash", "Cash from the drawer"), ("card", "Card"), ("transfer", "Bank transfer"), ("other", "Other")],
             help_text="Only “Cash from the drawer” is taken out of the day's cash. Leave empty if not known.")


class Migration(migrations.Migration):
    dependencies = [("finance", "0011_f1b_corrections")]

    operations = [
        migrations.AddField(model_name="expense", name="method", field=models.CharField(default="", **FIELD), preserve_default=False),
        migrations.AddField(model_name="cliniccost", name="method", field=models.CharField(default="", **FIELD), preserve_default=False),
    ]
