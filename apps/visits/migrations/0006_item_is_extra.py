from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('visits', '0005_item_doctor'),
    ]

    operations = [
        migrations.AddField(
            model_name='visititem',
            name='is_extra',
            field=models.BooleanField(default=False, verbose_name='other cost'),
        ),
    ]
