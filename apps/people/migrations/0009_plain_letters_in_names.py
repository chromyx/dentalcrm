"""Names typed with decorative letters in Meta forms ("𝑮𝒊𝒐𝒓𝒈𝒊𝒂") become plain letters, so they can be searched.
New leads are cleaned the same way when imported (apps/marketing/services.import_lead)."""

import unicodedata

from django.db import migrations

FIELDS = ("first_name", "last_name", "social_handle")


def plain(apps, schema_editor):
    Person = apps.get_model("people", "Person")
    for person in Person.objects.all().only("pk", *FIELDS):
        changed = {f: " ".join(unicodedata.normalize("NFKC", getattr(person, f)).split()) for f in FIELDS}
        changed = {f: v for f, v in changed.items() if v != getattr(person, f)}
        if changed:
            Person.objects.filter(pk=person.pk).update(**changed)


class Migration(migrations.Migration):
    dependencies = [("people", "0008_auto_tags")]

    operations = [migrations.RunPython(plain, migrations.RunPython.noop)]
