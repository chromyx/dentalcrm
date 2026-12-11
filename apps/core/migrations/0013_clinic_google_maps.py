"""Fill the clinic's Google Maps link (reviews and location, found 2026-11-26) when it is still empty."""

from django.db import migrations

DREAM_DENTAL = ("https://www.google.com/maps/place/Dream+Dental+Clinic+(Eda%26Gelda)/@41.3192276,19.8001429,17z/"
                "data=!4m6!3m5!1s0x135031073de56507:0x96b87dde908dd178!8m2!3d41.3192276!4d19.8001429!16s%2Fg%2F11j8zx6mnz")


def fill(apps, schema_editor):
    for clinic in apps.get_model("core", "ClinicSettings").objects.filter(google_maps_url=""):
        clinic.google_maps_url = DREAM_DENTAL
        clinic.save(update_fields=["google_maps_url"])


class Migration(migrations.Migration):
    dependencies = [("core", "0012_clinicsettings_google_maps_url")]
    operations = [migrations.RunPython(migrations.RunPython.noop, migrations.RunPython.noop)]  # KT2: DREAM's own data, `seed_dream` (fill)
