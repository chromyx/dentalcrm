# ID9: five exceptional actions granted per person. Nobody loses anything: every Admin today (is_staff, not Owner)
# gets the three that Admins could already do (give credit back, merge files, answer a doctor's request for the
# doctor); corrections of saved payments and exports were the Owner's only, and stay so. Staff had none.

from django.db import migrations

PRIVILEGES = [
    ("refunds", "Give a patient's unused credit back"),
    ("closed_day", "Change or remove a saved payment, also on a closed day"),
    ("merge", "Merge two patient files"),
    ("export", "Download exports"),
    ("schedule", "Book outside a doctor's hours for the doctor"),
]
ADMINS_HAD = ("refunds", "merge", "schedule")


def grant_today(apps, schema_editor):
    ContentType = apps.get_model("contenttypes", "ContentType")
    Permission = apps.get_model("auth", "Permission")
    User = apps.get_model("accounts", "User")
    ct, _ = ContentType.objects.get_or_create(app_label="accounts", model="user")
    perms = {code: Permission.objects.get_or_create(content_type=ct, codename=code, defaults={"name": name})[0]
             for code, name in PRIVILEGES}
    for user in User.objects.filter(is_staff=True, is_superuser=False):
        user.user_permissions.add(*(perms[code] for code in ADMINS_HAD))


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0003_email_confirmed"),
        ("auth", "0012_alter_user_first_name_max_length"),
        ("contenttypes", "0002_remove_content_type_name"),
    ]

    operations = [
        migrations.AlterModelOptions(
            name="user",
            options={"permissions": PRIVILEGES},
        ),
        migrations.RunPython(grant_today, migrations.RunPython.noop),
    ]
