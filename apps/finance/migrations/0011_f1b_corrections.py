# F1b: support's corrections (a reversal linked to the payment it corrects, the reason). Only adds; no payment changes.
# Back: `migrate finance 0010` (refused while a reversal or correction exists: those are the record, keep them).

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [("finance", "0010_f1_ledger")]

    operations = [
        migrations.AlterField(
            model_name="payment",
            name="kind",
            field=models.CharField(choices=[("deposit", "Deposit"), ("payment", "Payment"), ("refund", "Refund"),
                                            ("reversal", "Correction (reversal)")],
                                   default="payment", max_length=10, verbose_name="type"),
        ),
        migrations.AddField(
            model_name="payment",
            name="corrects",
            field=models.ForeignKey(blank=True, editable=False, null=True, on_delete=django.db.models.deletion.PROTECT,
                                    related_name="corrections", to="finance.payment"),
        ),
        migrations.AddField(
            model_name="payment",
            name="reason",
            field=models.CharField(blank=True, editable=False, max_length=300),
        ),
    ]
