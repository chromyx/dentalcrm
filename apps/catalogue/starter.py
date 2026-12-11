"""Kartela's starter kit for a new clinic (KT2): common treatments in Albanian, English and Italian **without prices**,
and one consent-form template in Albanian. Optional: the clinic adds it from an empty price list, then fills its own
prices (or imports its own list). Safe twice: nothing that already exists is added again or changed."""

from decimal import Decimal

from django.db import transaction

# (key, English, Italian, Albanian)
CATEGORIES = [
    ("diagnostics", "Diagnostics", "Diagnostica", "Diagnostikë"),
    ("hygiene", "Hygiene and prevention", "Igiene e prevenzione", "Higjienë dhe parandalim"),
    ("conservative", "Conservative", "Conservativa", "Konservativë"),
    ("endodontics", "Endodontics", "Endodonzia", "Endodonti"),
    ("surgery", "Surgery", "Chirurgia", "Kirurgji"),
    ("implants", "Implants", "Implantologia", "Implantologji"),
    ("prosthetics", "Prosthetics", "Protesi", "Protetikë"),
    ("orthodontics", "Orthodontics", "Ortodonzia", "Ortodonci"),
    ("aesthetics", "Aesthetics", "Estetica", "Estetikë"),
    ("children", "Children", "Pedodonzia", "Pedodonci"),
]

# (category, English, Italian, Albanian, unit)
SERVICES = [
    ("diagnostics", "Consultation and check-up", "Visita e controllo", "Konsultë dhe kontroll", "treatment"),
    ("diagnostics", "Intraoral X-ray", "Radiografia endorale", "Radiografi intraorale", "each"),
    ("diagnostics", "Panoramic X-ray (OPG)", "Ortopanoramica (OPT)", "Radiografi panoramike (OPG)", "each"),
    ("diagnostics", "3D CT scan (CBCT)", "TAC 3D (CBCT)", "Skaner 3D (CBCT)", "each"),
    ("hygiene", "Professional cleaning", "Pulizia dentale professionale", "Pastrim profesional i dhëmbëve", "treatment"),
    ("hygiene", "Fluoride application", "Fluoroprofilassi", "Aplikim fluori", "treatment"),
    ("hygiene", "Fissure sealant", "Sigillatura dei solchi", "Silant i fisurave", "each"),
    ("conservative", "Composite filling, small", "Otturazione in composito, piccola", "Mbushje kompozit, e vogël", "each"),
    ("conservative", "Composite filling, large", "Otturazione in composito, grande", "Mbushje kompozit, e madhe", "each"),
    ("conservative", "Temporary filling", "Otturazione provvisoria", "Mbushje e përkohshme", "each"),
    ("endodontics", "Root canal treatment, one canal", "Devitalizzazione, un canale", "Mjekim kanali, një kanal", "each"),
    ("endodontics", "Root canal treatment, two canals", "Devitalizzazione, due canali", "Mjekim kanali, dy kanale", "each"),
    ("endodontics", "Root canal treatment, three or more canals", "Devitalizzazione, tre o più canali", "Mjekim kanali, tre ose më shumë kanale", "each"),
    ("endodontics", "Root canal retreatment", "Ritrattamento canalare", "Rimjekim kanali", "each"),
    ("surgery", "Simple extraction", "Estrazione semplice", "Heqje dhëmbi e thjeshtë", "each"),
    ("surgery", "Surgical extraction", "Estrazione chirurgica", "Heqje dhëmbi kirurgjikale", "each"),
    ("surgery", "Wisdom tooth extraction", "Estrazione del dente del giudizio", "Heqje e dhëmbit të pjekurisë", "each"),
    ("surgery", "Bone graft", "Innesto osseo", "Graft kockor", "each"),
    ("surgery", "Sinus lift", "Rialzo del seno mascellare", "Ngritje e sinusit (sinus lift)", "each"),
    ("surgery", "Membrane", "Membrana", "Membranë", "each"),
    ("implants", "Dental implant", "Impianto dentale", "Implant dentar", "each"),
    ("implants", "Abutment", "Moncone", "Abutment", "each"),
    ("implants", "Implant crown", "Corona su impianto", "Kurorë mbi implant", "each"),
    ("prosthetics", "Zirconia crown", "Corona in zirconia", "Kurorë zirkoni", "each"),
    ("prosthetics", "Metal-ceramic crown", "Corona in metallo-ceramica", "Kurorë metal-qeramike", "each"),
    ("prosthetics", "E-max crown", "Corona in E-max", "Kurorë E-max", "each"),
    ("prosthetics", "Temporary crown", "Corona provvisoria", "Kurorë e përkohshme", "each"),
    ("prosthetics", "Post and core", "Perno moncone", "Kunj dhe rindërtim", "each"),
    ("prosthetics", "Complete denture", "Protesi totale", "Protezë totale", "arch"),
    ("prosthetics", "Partial denture", "Protesi parziale", "Protezë e pjesshme", "arch"),
    ("prosthetics", "Denture repair", "Riparazione della protesi", "Riparim proteze", "each"),
    ("orthodontics", "Fixed braces", "Apparecchio fisso", "Aparat fiks", "arch"),
    ("orthodontics", "Clear aligners", "Allineatori trasparenti", "Aligner transparentë", "treatment"),
    ("orthodontics", "Retainer", "Contenzione", "Retainer", "arch"),
    ("aesthetics", "Teeth whitening", "Sbiancamento dei denti", "Zbardhim dhëmbësh", "treatment"),
    ("aesthetics", "Porcelain veneer", "Faccetta in ceramica", "Faqëz porcelani", "each"),
    ("aesthetics", "Composite veneer", "Faccetta in composito", "Faqëz kompozit", "each"),
    ("children", "Milk tooth filling", "Otturazione dente da latte", "Mbushje dhëmbi qumështi", "each"),
    ("children", "Milk tooth extraction", "Estrazione dente da latte", "Heqje dhëmbi qumështi", "each"),
    ("children", "Pulpotomy", "Pulpotomia", "Pulpotomi", "each"),
]

CONSENT_TITLE_SQ = "Pëlqim i informuar për trajtim dentar"
CONSENT_TITLE_EN = "Informed consent for dental treatment"
CONSENT_BODY_SQ = (
    "Unë, i/e nënshkruari/a, deklaroj se mjeku më ka shpjeguar në gjuhë të kuptueshme diagnozën, trajtimin e propozuar, "
    "alternativat e mundshme, përfitimet, rreziqet dhe ndërlikimet e mundshme, si dhe kostot e trajtimit.\n\n"
    "Kam pasur mundësi të bëj pyetje dhe kam marrë përgjigje të qarta. Kam informuar mjekun për gjendjen time "
    "shëndetësore, alergjitë dhe ilaçet që marr.\n\n"
    "Jap pëlqimin tim të lirë për kryerjen e trajtimit të përshkruar më sipër. E di që mund ta tërheq këtë pëlqim "
    "në çdo kohë para fillimit të trajtimit.\n\n"
    "Klinika e plotëson dhe e ndryshon këtë tekst sipas trajtimeve të saj (Cilësimet → Tekstet e preventivit)."
)


@transaction.atomic
def add_starter_kit():
    """Add the treatments and the consent template that are not there yet. Returns how many treatments were added."""
    from apps.core.models import ClinicSettings

    from .models import Service, ServiceCategory, TextBlock

    currency = ClinicSettings.get().default_currency
    start = (ServiceCategory.objects.order_by("-order").values_list("order", flat=True).first() or 0) + 1
    categories = {}
    for i, (key, en, it, _sq) in enumerate(CATEGORIES):
        categories[key] = ServiceCategory.objects.get_or_create(name_en=en, defaults={"name_it": it, "order": start + i})[0]
    existing = {name.lower() for name in Service.all_objects.values_list("name_en", flat=True)}
    added = 0
    for order, (key, en, it, sq, unit) in enumerate(SERVICES, 1):
        if en.lower() in existing:
            continue
        Service.objects.create(category=categories[key], name_en=en, name_it=it, name_sq=sq, unit=unit,
                               price=Decimal("0"), currency=currency, order=order)
        added += 1
    if not TextBlock.all_objects.filter(kind=TextBlock.Kind.CONSENT).exists():
        TextBlock.objects.create(kind=TextBlock.Kind.CONSENT, title_en=CONSENT_TITLE_EN, title_sq=CONSENT_TITLE_SQ,
                                 body_sq=CONSENT_BODY_SQ, order=1)
    return added
