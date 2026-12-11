import logging
from pathlib import Path

from django.core.files.base import ContentFile
from django.db import migrations

SEED = Path(__file__).resolve().parent.parent / "seed" / "garanzia_implanto_10_anni_it.pdf"


def seed(apps, schema_editor):
    """The clinic's 10-year implant warranty (2026-10-26), so every preventiv PDF ends with it from the first deploy.
    It can be replaced or removed in Settings. A storage problem never stops the deploy: it is uploaded by hand then."""
    clinic = apps.get_model("core", "ClinicSettings").objects.first()
    if clinic is None or clinic.warranty_pdf or not SEED.exists():
        return
    try:
        clinic.warranty_pdf.save("warranty-garanzia-implanto-10-anni.pdf", ContentFile(SEED.read_bytes()), save=True)
    except Exception as exc:
        logging.getLogger(__name__).warning("Warranty PDF not stored, upload it in Settings: %s", exc)


class Migration(migrations.Migration):
    dependencies = [("core", "0009_warranty_pdf")]

    operations = [migrations.RunPython(migrations.RunPython.noop, migrations.RunPython.noop)]  # KT2: DREAM's own data, `seed_dream` (seed)
