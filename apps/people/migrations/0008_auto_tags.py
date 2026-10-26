"""Create the automatic tags (apps/people/auto_tags.py) so the lists can filter by them from the start.
The hourly task (people.refresh_auto_tags) then sets them on everyone."""

from django.db import migrations

NAMES = {
    "in_clinic": "In the clinic now", "visit_booked": "Visit booked", "flight_booked": "Flight booked",
    "hotel_booked": "Hotel booked", "video_booked": "Video call booked", "quote_sent": "Preventiv sent",
    "quote_accepted": "Preventiv accepted", "quote_expired": "Preventiv expired", "payment_due": "Payment due",
    "treatment_done": "Treatment finished",
}


def create(apps, schema_editor):
    Tag = apps.get_model("core", "Tag")
    for key, name in NAMES.items():
        if Tag.objects.filter(key=key).exists():
            continue
        same_name = Tag.objects.filter(name__iexact=name).first()
        if same_name:
            same_name.key = key
            same_name.save(update_fields=["key"])
        else:
            Tag.objects.create(key=key, name=name)


class Migration(migrations.Migration):
    dependencies = [("people", "0007_preventivi_help"), ("core", "0008_tag_key")]

    operations = [migrations.RunPython(create, migrations.RunPython.noop)]
