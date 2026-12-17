from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("finance", "0021_intake_mentions")]
    operations = [
        migrations.AddField(model_name="dayclose", name="period_start",
                            field=models.DateField(null=True, editable=False)),
    ]
