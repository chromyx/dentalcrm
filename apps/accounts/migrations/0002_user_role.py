"""KT3: each login gets a role from today's flags: superuser → Owner, staff flag → Admin, others → Staff."""

from django.db import migrations, models


def from_flags(apps, schema_editor):
    User = apps.get_model("accounts", "User")
    for user in User.objects.all():
        user.role = "owner" if user.is_superuser else "admin" if user.is_staff else "staff"
        user.save(update_fields=["role"])


class Migration(migrations.Migration):
    dependencies = [("accounts", "0001_initial")]
    operations = [
        migrations.AddField(
            model_name="user", name="role",
            field=models.CharField(choices=[("owner", "Owner"), ("admin", "Admin"), ("staff", "Staff")], default="staff",
                                   max_length=10, verbose_name="role"),
        ),
        migrations.RunPython(from_flags, migrations.RunPython.noop),
    ]
