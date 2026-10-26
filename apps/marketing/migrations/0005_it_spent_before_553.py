from decimal import Decimal

from django.db import migrations


def correct(apps, schema_editor):
    """The clinic's correction (2026-10-26): Dream Dental IT has cost €1,277 in all, of which €724 are the 181 leads
    already in the CRM at €4 each; so €553 was spent before the CRM, not €1,277."""
    apps.get_model("marketing", "CampaignGroup").objects.filter(
        name="Dream Dental IT", spent_before=Decimal("1277.00")).update(spent_before=Decimal("553.00"))


class Migration(migrations.Migration):
    dependencies = [("marketing", "0004_fixed_cost_per_lead")]

    operations = [migrations.RunPython(correct, migrations.RunPython.noop)]
