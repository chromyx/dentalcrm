from django.db import migrations


def from_phone(apps, schema_editor):
    """Nationality from the phone prefix (+33 → France) wherever it is still empty (clinic, 2026-10-28)."""
    import phonenumbers
    from phonenumbers import geocoder

    Person = apps.get_model("people", "Person")
    for person in Person.objects.filter(nationality="").exclude(phone=""):
        try:
            region = phonenumbers.region_code_for_number(phonenumbers.parse(person.phone))
        except phonenumbers.NumberParseException:
            continue
        if not region or region == "ZZ":
            continue
        try:  # +39 is shared with the Vatican: name the region (IT → Italy) instead of the shared prefix
            country = geocoder._region_display_name(region, "en") or region
        except Exception:
            country = region
        if country:
            Person.objects.filter(pk=person.pk).update(nationality=country[:60])


class Migration(migrations.Migration):
    dependencies = [("people", "0011_older_leads")]

    operations = [migrations.RunPython(from_phone, migrations.RunPython.noop)]
