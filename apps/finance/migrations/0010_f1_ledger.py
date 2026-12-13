# F1a: dollars on payments, frozen cross-currency amounts, credit returns, credit used on visits, the day close.
# Only adds (and widens the payment currency choices): no existing payment changes. Back: `migrate finance 0009`
# (refused while CreditUse or DayClose rows exist, or a payment is in USD: remove those by hand first).

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("finance", "0009_payment_request_key"),
        ("people", "0016_person_referral_pct"),
        ("visits", "0007_pricing_later"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AlterField(
            model_name="payment",
            name="currency",
            field=models.CharField(choices=[("EUR", "EUR (€)"), ("ALL", "ALL (lek)"), ("USD", "USD ($)")], default="EUR",
                                   max_length=3, verbose_name="currency"),
        ),
        migrations.AddField(
            model_name="payment",
            name="applied_amount",
            field=models.DecimalField(blank=True, decimal_places=2, editable=False, max_digits=12, null=True),
        ),
        migrations.AddField(
            model_name="payment",
            name="applied_from",
            field=models.DecimalField(blank=True, decimal_places=2, editable=False, max_digits=12, null=True),
        ),
        migrations.AddField(
            model_name="payment",
            name="applied_rate",
            field=models.DecimalField(blank=True, decimal_places=6, editable=False, max_digits=14, null=True),
        ),
        migrations.AddField(
            model_name="payment",
            name="refund_of",
            field=models.ForeignKey(blank=True, editable=False, null=True,
                                    on_delete=django.db.models.deletion.PROTECT, related_name="returns",
                                    to="finance.payment"),
        ),
        migrations.CreateModel(
            name="CreditUse",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("amount", models.DecimalField(decimal_places=2, max_digits=12)),
                ("applied_amount", models.DecimalField(decimal_places=2, max_digits=12)),
                ("rate", models.DecimalField(blank=True, decimal_places=6, max_digits=14, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("created_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL,
                                                 related_name="+", to=settings.AUTH_USER_MODEL)),
                ("payment", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="credit_uses",
                                              to="finance.payment")),
                ("person", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="credit_uses",
                                             to="people.person")),
                ("visit", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="credit_uses",
                                            to="visits.visit")),
            ],
            options={"ordering": ["created_at", "pk"]},
        ),
        migrations.CreateModel(
            name="DayClose",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("day", models.DateField(unique=True, verbose_name="day")),
                ("totals", models.JSONField(default=dict)),
                ("note", models.CharField(blank=True, max_length=300, verbose_name="reason for a difference")),
                ("closed_at", models.DateTimeField(auto_now_add=True)),
                ("closed_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL,
                                                related_name="+", to=settings.AUTH_USER_MODEL)),
            ],
            options={"verbose_name": "day close", "verbose_name_plural": "day closes", "ordering": ["-day"]},
        ),
    ]
