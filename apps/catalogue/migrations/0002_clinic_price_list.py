"""Starting price list and preventiv texts, from the clinic's price list (2026-10-25) and existing preventivs.

Everything here is ordinary data: edit, deactivate or remove it in the app (Settings -> Price list).
"""

from decimal import Decimal

from django.db import migrations

CATEGORIES = [
    ("implants", "Implants", "Implantologia"),
    ("prosthetics", "Prosthetics", "Protesi"),
    ("conservative", "Conservative", "Conservativa"),
    ("diagnostics", "Diagnostics", "Diagnostica"),
]

# (category, name_en, name_it, price, standard_price, included, unit)
SERVICES = [
    ("implants", "Premium titanium dental implant + abutment", "Impianto dentale premium in titanio + moncone", "300", "700", False, "each"),
    ("implants", "Prosthetic abutment", "Moncone protesico", "75", None, False, "each"),
    ("prosthetics", "Zirconia crown", "Corona definitiva in zirconia", "150", "300", False, "each"),
    ("prosthetics", "Metal-ceramic crown", "Corona definitiva in metallo-ceramica", "90", None, False, "each"),
    ("prosthetics", "Titanium bar / support structure", "Barra in titanio / struttura di supporto", "250", None, False, "each"),
    ("conservative", "Filling / root-canal filling", "Otturazione / otturazione con devitalizzazione", "40", "80", False, "each"),
    ("diagnostics", "Implant study + 3D scan + treatment planning", "Studio implantare + TAC 3D + pianificazione", "0", None, True, "treatment"),
    ("implants", "Immediate loading protocol", "Protocollo di carico immediato", "0", None, True, "treatment"),
]

# (kind, title_en, title_it, body_en, body_it, default_on, suggest_above)
TEXTS = [
    ("clinical", "First visit – implant phase", "Prima visita – fase implantare",
     "Clinical examination, radiological diagnostics / 3D CT scan when indicated, surgical planning and placement of the implants.",
     "Visita clinica, diagnostica radiologica/TAC 3D quando indicata, pianificazione chirurgica e inserimento degli impianti.",
     False, None),
    ("clinical", "Second visit – prosthetic phase", "Seconda visita – fase protesica",
     "After the healing period indicated by the doctor: implant check, definitive impressions/scans, aesthetic and chewing try-ins, and delivery of the definitive crowns.",
     "Dopo il periodo di guarigione indicato dal medico: controllo implantare, impronte/scansioni definitive, prove estetiche e masticatorie e consegna delle corone definitive.",
     False, None),
    ("included", "Included services – treatments above €3,000", "Servizi inclusi – trattamenti sopra €3.000",
     "- Hotel accommodation for 3 nights during the first visit.\n- Flight ticket refund up to €90 for the first visit.\n- Airport – hotel/clinic – airport transfers for both visits.",
     "- Hotel per 3 notti durante la prima visita.\n- Rimborso del biglietto aereo fino a €90 per la prima visita.\n- Transfer aeroporto – hotel/clinica – aeroporto per entrambe le visite.",
     False, "3000"),
    ("diagnostics", "Diagnostics included", "Diagnostica inclusa",
     "Clinical examination, implant study, 3D scan when indicated and treatment planning are included.",
     "Visita clinica, studio implantare, TAC 3D quando indicata e pianificazione del trattamento sono inclusi.",
     False, None),
    ("payment", "Payment 50/50", "Pagamento 50/50",
     "First visit: 50% of the total.\nSecond visit: 50% of the total.",
     "Prima visita: 50% del totale.\nSeconda visita: 50% del totale.",
     False, None),
    ("materials", "Materials and quality", "Materiali e qualità",
     "Premium titanium implants and definitive crowns. The clinic follows European quality protocols and applicable CE/ISO standards.",
     "Impianti premium in titanio e corone definitive. La clinica segue protocolli qualitativi europei e standard CE/ISO applicabili.",
     True, None),
    ("note", "Clinical note", "Nota clinica",
     "The time between the first and second visit is set by the doctor based on healing and osseointegration of the implants. The definitive plan is confirmed after clinical examination and radiological diagnostics.",
     "I tempi tra la prima e la seconda visita vengono stabiliti dal medico in base alla guarigione e all'osteointegrazione degli impianti. Il piano definitivo viene confermato dopo visita clinica e diagnostica radiologica.",
     True, None),
]


def seed(apps, schema_editor):
    Category = apps.get_model("catalogue", "ServiceCategory")
    Service = apps.get_model("catalogue", "Service")
    TextBlock = apps.get_model("catalogue", "TextBlock")
    cats = {}
    for order, (key, en, it) in enumerate(CATEGORIES):
        cats[key], _ = Category.objects.get_or_create(name_en=en, defaults={"name_it": it, "order": order})
    for order, (cat, en, it, price, std, included, unit) in enumerate(SERVICES):
        Service.objects.get_or_create(name_en=en, defaults={
            "category": cats[cat], "name_it": it, "price": Decimal(price), "unit": unit,
            "standard_price": Decimal(std) if std else None, "included": included, "order": order,
        })
    for order, (kind, ten, tit, ben, bit, default_on, above) in enumerate(TEXTS):
        TextBlock.objects.get_or_create(title_en=ten, defaults={
            "kind": kind, "title_it": tit, "body_en": ben, "body_it": bit, "default_on": default_on,
            "suggest_above": Decimal(above) if above else None, "order": order,
        })


class Migration(migrations.Migration):
    dependencies = [("catalogue", "0001_initial")]

    operations = [migrations.RunPython(migrations.RunPython.noop, migrations.RunPython.noop)]  # KT2: DREAM's own data, `seed_dream` (seed)
