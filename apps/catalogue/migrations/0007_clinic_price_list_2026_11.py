"""The clinic's full price list of further treatments (2026-11-18). Everything already in the price list is kept;
a treatment already there (same Italian or English name) is left as it is, so this is safe to run on the live CRM.

"(Non Inclusi in Offerta)" from the clinic's sheet is stored as the price-list note, not in the name, so the name reads
well on a preventiv line and the note is printed only on the price list page.
"""

from decimal import Decimal

from django.db import migrations

NEW_CATEGORIES = [
    ("Oral surgery", "Chirurgia orale"),
    ("Aesthetics and orthodontics", "Estetica e ortodonzia"),
]

NI, UM, NONE = "not_included", "unless_mentioned", ""

# (category name_en, name_it, name_en, price, unit, note)
SERVICES = [
    ("Aesthetics and orthodontics", "Composite Bonding Veneers", "Composite bonding veneers", "70", "each", NONE),
    ("Implants", "Innesto osseo", "Bone graft", "400", "each", NI),
    ("Oral surgery", "Estrazione normale", "Simple tooth extraction", "20", "each", NI),
    ("Oral surgery", "Estrazione dente del giudizio", "Wisdom tooth extraction", "70", "each", NI),
    ("Conservative", "Devitalizzazione del dente", "Root canal treatment", "60", "each", NI),
    ("Oral surgery", "Decorticazione del dente", "Tooth decortication", "30", "each", NI),
    ("Conservative", "Otturazione carie grado 2", "Filling – grade 2 caries", "55", "each", NI),
    ("Conservative", "Otturazione carie grado 3", "Filling – grade 3 caries", "80", "each", NI),
    ("Implants", "Rialzo del seno mascellare", "Sinus lift", "800", "each", NI),
    ("Implants", "Mini rialzo del seno mascellare", "Mini sinus lift", "400", "each", NI),
    ("Implants", "Moncone", "Abutment", "140", "each", NI),
    ("Implants", "MUA", "MUA (multi-unit abutment)", "150", "each", NI),
    ("Implants", "Cementazione MU", "MU cementation", "25", "each", NI),
    ("Implants", "Solo innesto osseo", "Bone graft only", "300", "gram", NI),
    ("Oral surgery", "Gengivoplastica", "Gingivoplasty", "250", "each", NI),
    ("Prosthetics", "Ricostruzione con vite", "Screw-retained reconstruction", "100", "each", NI),
    ("Aesthetics and orthodontics", "Faccetta Emax", "E.max veneer", "370", "each", NI),
    ("Implants", "Perno implantare Hiossen", "Hiossen implant", "360", "each", NONE),
    ("Prosthetics", "Protesi con barre Biquarz", "Prosthesis on Biquarz bars", "1500", "each", NI),
    ("Prosthetics", "Protesi con barre metalliche", "Prosthesis on metal bars", "1250", "each", NI),
    ("Prosthetics", "Dente in metallo-ceramica", "Metal-ceramic tooth", "110", "each", UM),
    ("Prosthetics", "Dente in zirconia ZirconZahn Prettau", "ZirconZahn Prettau zirconia tooth", "180", "each", UM),
    ("Prosthetics", "Barra in titanio", "Titanium bar", "700", "each", NI),
    ("Prosthetics", "Barra in cobalto-cromo", "Cobalt-chrome bar", "500", "each", NI),
    ("Conservative", "Pulizia dentale", "Dental cleaning", "60", "each", NI),
    ("Aesthetics and orthodontics", "Sbiancamento", "Teeth whitening", "120", "session", NI),
    ("Implants", "Membrana", "Membrane", "300", "each", NI),
    ("Oral surgery", "Rimozione impianto oppure rimozione fixture", "Implant or fixture removal", "100", "each", NONE),
    ("Aesthetics and orthodontics", "Invisalign", "Invisalign", "1000", "arch", NONE),
]


def add(apps, schema_editor):
    Category = apps.get_model("catalogue", "ServiceCategory")
    Service = apps.get_model("catalogue", "Service")
    start = (Category.objects.order_by("-order").values_list("order", flat=True).first() or 0) + 1
    for i, (en, it) in enumerate(NEW_CATEGORIES):
        Category.objects.get_or_create(name_en=en, defaults={"name_it": it, "order": start + i})
    cats = {c.name_en: c for c in Category.objects.all()}
    order = (Service.objects.order_by("-order").values_list("order", flat=True).first() or 0) + 1
    for i, (cat, it, en, price, unit, note) in enumerate(SERVICES):
        if Service.objects.filter(name_it__iexact=it).exists() or Service.objects.filter(name_en__iexact=en).exists():
            continue
        Service.objects.create(category=cats.get(cat), name_it=it, name_en=en, price=Decimal(price), unit=unit,
                               price_list_note=note, order=order + i)


class Migration(migrations.Migration):
    dependencies = [("catalogue", "0006_price_list_note_units")]
    operations = [migrations.RunPython(migrations.RunPython.noop, migrations.RunPython.noop)]  # KT2: DREAM's own data, `seed_dream` (add)
