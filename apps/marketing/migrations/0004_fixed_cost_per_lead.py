from datetime import date
from decimal import Decimal

from django.db import migrations, models


def dream_dental_it(apps, schema_editor):
    """The clinic's figures (2026-10-26): Dream Dental IT leads cost €4 each, €1,277 spent until 26.10.2026."""
    CampaignGroup = apps.get_model("marketing", "CampaignGroup")
    CampaignGroup.objects.filter(name="Dream Dental IT", cost_per_lead__isnull=True).update(
        cost_per_lead=Decimal("4.00"), spent_before=Decimal("1277.00"), counted_from=date(2026, 10, 27))  # corrected to €553 in 0005


class Migration(migrations.Migration):
    dependencies = [("marketing", "0003_campaign_groups")]

    operations = [
        migrations.AddField("campaigngroup", "cost_per_lead", models.DecimalField(blank=True, decimal_places=2, max_digits=8, null=True, verbose_name="fixed cost per lead (€)")),
        migrations.AddField("campaigngroup", "spent_before", models.DecimalField(blank=True, decimal_places=2, max_digits=10, null=True, verbose_name="spent before (€)")),
        migrations.AddField("campaigngroup", "counted_from", models.DateField(blank=True, null=True, verbose_name="counted from")),
        migrations.RunPython(dream_dental_it, migrations.RunPython.noop),
    ]
