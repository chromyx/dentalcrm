"""Albanian names for the price list, for Klinika's quick list and receipts (owner, 2026-12-10).

Matched on the Italian name, else the English one; a name already typed in the price list is never overwritten.
Treatments added later (or not matched here) show their Italian name until someone types the Albanian one.
"""

from django.db import migrations

BY_IT = {
    "impianto dentale premium in titanio + moncone": "Implant dentar premium titani + abutment",
    "impianto dentale premium in titanio": "Implant dentar premium titani",          # live names (2026-12-10)
    "otturazione con devitalizzazione": "Mbushje me devitalizim",
    "sbiancamento dei denti": "Zbardhim dhëmbësh",
    "moncone protesico": "Abutment protetik",
    "protocollo di carico immediato": "Protokoll ngarkimi të menjëhershëm",
    "innesto osseo": "Graft kockor",
    "rialzo del seno mascellare": "Ngritje e sinusit (sinus lift)",
    "mini rialzo del seno mascellare": "Mini ngritje e sinusit",
    "moncone": "Abutment",
    "mua": "MUA (abutment multi-unit)",
    "cementazione mu": "Çimentim MU",
    "solo innesto osseo": "Vetëm graft kockor",
    "perno implantare hiossen": "Implant Hiossen",
    "membrana": "Membranë",
    "corona definitiva in zirconia": "Kurorë zirkoni",
    "corona definitiva in metallo-ceramica": "Kurorë metal-qeramike",
    "barra in titanio / struttura di supporto": "Bar titani / strukturë mbështetëse",
    "ricostruzione con vite": "Rindërtim me vidë",
    "protesi con barre biquarz": "Protezë me bare Biquarz",
    "protesi con barre metalliche": "Protezë me bare metalike",
    "dente in metallo-ceramica": "Dhëmb metal-qeramik",
    "dente in zirconia zirconzahn prettau": "Dhëmb zirkoni ZirconZahn Prettau",
    "barra in titanio": "Bar titani",
    "barra in cobalto-cromo": "Bar kobalt-krom",
    "otturazione / otturazione con devitalizzazione": "Mbushje / mbushje me devitalizim",
    "devitalizzazione del dente": "Devitalizim i dhëmbit",
    "otturazione carie grado 2": "Mbushje karies shkalla 2",
    "otturazione carie grado 3": "Mbushje karies shkalla 3",
    "pulizia dentale": "Pastrim dhëmbësh",
    "pulizia dei denti": "Pastrim dhëmbësh",
    "studio implantare + tac 3d + pianificazione": "Studim implanti + skaner 3D + planifikim",
    "estrazione normale": "Heqje dhëmbi e thjeshtë",
    "estrazione dente del giudizio": "Heqje e dhëmbit të pjekurisë",
    "decorticazione del dente": "Dekortikim i dhëmbit",
    "gengivoplastica": "Gingivoplastikë",
    "rimozione impianto oppure rimozione fixture": "Heqje implanti ose fixture",
    "composite bonding veneers": "Faseta kompozit (bonding)",
    "faccetta emax": "Fasetë E.max",
    "sbiancamento": "Zbardhim dhëmbësh",
    "invisalign": "Invisalign",
}
BY_EN = {
    "nano-ceramic crown": "Kurorë nano-qeramike",
}


def fill(apps, schema_editor):
    Service = apps.get_model("catalogue", "Service")
    for s in Service.objects.filter(name_sq=""):
        name = BY_IT.get(s.name_it.strip().lower()) or BY_EN.get(s.name_en.strip().lower())
        if name:
            s.name_sq = name
            s.save(update_fields=["name_sq"])


class Migration(migrations.Migration):
    dependencies = [("catalogue", "0008_service_name_sq")]
    operations = [migrations.RunPython(fill, migrations.RunPython.noop)]
