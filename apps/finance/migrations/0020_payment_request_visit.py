# Q1 closure: the visit a keyed payment page asked for (0 = credit), so a retry is compared with the intent.
# Additive and nullable: older rows stay as they are (null = not recorded).
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("finance", "0019_l1_review")]

    operations = [
        migrations.AddField(
            model_name="payment",
            name="request_visit",
            field=models.PositiveIntegerField(blank=True, editable=False, null=True),
        ),
    ]
