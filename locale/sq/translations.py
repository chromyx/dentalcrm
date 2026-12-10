"""Albanian (Shqip) texts. First Klinika, its receipts, the menu and the login page (2026-12-09); every other text shows
in English until it is added here. Edit here, then run:  docker compose exec web python locale/sq/translations.py
(after `makemessages -l it -l sq`, see docs/SETUP.md). It reuses the filler of locale/it/translations.py."""

import importlib.util
from pathlib import Path

SQ = {
    # Menu and page layout
    "Today": "Sot",
    "Leads": "Kontakte",
    "Patients": "Pacientët",
    "Preventivi": "Preventivat",
    "Finances": "Financat",
    "Calendar": "Kalendari",
    "Campaigns": "Fushatat",
    "Settings": "Cilësimet",
    "Main menu": "Menuja kryesore",
    "New leads not contacted yet": "Kontakte të reja ende pa u kontaktuar",
    "Follow-ups due": "Ndjekje për t'u bërë",
    "Planned in roadmap step": "Planifikuar në hapin",
    "Logged in as": "Hyrë si",
    "Log out": "Dil",
    "Change password": "Ndrysho fjalëkalimin",
    "Search": "Kërko",
    "Local test copy on this computer: sample data and test payments, not the live clinic's numbers.":
        "Kopje prove në këtë kompjuter: të dhëna shembull dhe pagesa prove, jo shifrat e vërteta të klinikës.",
    "Quick navigation": "Lëvizje e shpejtë",
    "Add": "Shto",
    "More": "Më shumë",
    "New patient": "Pacient i ri",
    "full form": "formular i plotë",
    "Find a person to log a contact": "Gjej një person për të shënuar një kontakt",
    "Remove": "Hiq",
    "Undo": "Kthe mbrapsht",
    "Also open right now by:": "E hapur tani edhe nga:",
    "Yes": "Po",
    "Cancel": "Anulo",
    "Page %(n)s of %(total)s": "Faqja %(n)s nga %(total)s",
    "Previous": "E mëparshmja",
    "Next": "Tjetra",
    "Close": "Mbyll",
    "Developer": "Zhvilluesi",
    "Built and supported by": "Ndërtuar dhe mbështetur nga",
    "CRM built and supported by": "CRM e ndërtuar dhe mbështetur nga",
    "Save": "Ruaj",
    "Saved.": "U ruajt.",
    "optional": "jo e detyrueshme",
    "Please check the highlighted fields. Nothing was saved.": "Kontrolloni fushat e shënuara. Nuk u ruajt asgjë.",
    # Login page
    "Log in": "Hyr",
    "The %(name)s team's CRM. No account yet? Ask your administrator.":
        "CRM-ja e ekipit të %(name)s. Nuk keni llogari? Pyesni administratorin.",
    "Wrong username or password.": "Emri i përdoruesit ose fjalëkalimi është i gabuar.",
    "Username": "Emri i përdoruesit",
    "Password": "Fjalëkalimi",
    "Show": "Shfaq",
    "Hide": "Fshih",
    "Caps Lock is on.": "Caps Lock është i ndezur.",
    # Klinika: the page and the new patient screen
    "Treatment, price, receipt, photos": "Trajtimi, çmimi, fatura, fotot",
    "Been here before?": "Ka qenë më parë këtu?",
    "Name or phone": "Emri ose telefoni",
    "Find": "Gjej",
    "New visit": "Vizitë e re",
    "File": "Kartela",
    "Nobody found. Use the big button to add them.": "Nuk u gjet askush. Përdorni butonin e madh për ta shtuar.",
    "owes": "detyrohet",
    "No patients registered today yet.": "Ende asnjë pacient i regjistruar sot.",
    "Patient": "Pacienti",
    "first name": "emri",
    "last name": "mbiemri",
    "phone": "telefoni",
    "doctor": "doktori",
    "date": "data",
    "currency": "monedha",
    "No EUR → ALL exchange rate in Settings yet: prices from the price list are filled in euros only.":
        "Ende nuk ka kurs EUR → ALL te Cilësimet: çmimet nga lista plotësohen vetëm në euro.",
    "What was done": "Çfarë u bë",
    "Pick from the price list or write the treatment. Tap 🦷 to choose the teeth. The price is per tooth (or per treatment without teeth).":
        "Zgjidhni nga lista e çmimeve ose shkruani trajtimin. Prekni 🦷 për të zgjedhur dhëmbët. Çmimi është për dhëmb (ose për trajtim pa dhëmbë).",
    "Treatment": "Shërbimi",
    "e.g. Zirconia crown, Filling": "p.sh. Kurorë zirkoni, Mbushje",
    "Teeth": "Dhëmbët",
    "Pick teeth": "Zgjidh dhëmbët",
    "Price": "Çmimi",
    "Add a treatment": "Shto trajtim",
    "Total": "Totali",
    "Payment": "Pagesa",
    "paid now": "paguar tani",
    "how they paid": "si pagoi",
    "Cash": "Para në dorë",
    "Card": "Kartë",
    "Bank transfer": "Transfertë bankare",
    "Other": "Tjetër",
    "If they pay less than the total, the rest shows as owed in their file.":
        "Nëse paguan më pak se totali, pjesa tjetër shfaqet si borxh në kartelën e tij.",
    "Photos and X-rays": "Foto dhe rëntgen",
    "Choose or take photos": "Zgjidhni ose bëni foto",
    "photos are": "fotot janë",
    "X-ray": "Rëntgen",
    "Photo before": "Foto para",
    "Photo after": "Foto pas",
    "note (never printed)": "shënim (nuk printohet kurrë)",
    "Save and show the receipt": "Ruaj dhe shfaq faturën",
    "Write the patient's name.": "Shkruani emrin e pacientit.",
    "Row %(n)s: write the treatment.": "Rreshti %(n)s: shkruani trajtimin.",
    "Row %(n)s: %(error)s": "Rreshti %(n)s: %(error)s",
    "Row %(n)s: the price must be a number.": "Rreshti %(n)s: çmimi duhet të jetë numër.",
    "Row %(n)s: write the price.": "Rreshti %(n)s: shkruani çmimin.",
    "Add at least one treatment.": "Shtoni të paktën një trajtim.",
    "The amount paid cannot be negative.": "Shuma e paguar nuk mund të jetë negative.",
    "Saved. Receipt %(number)s is ready to print.": "U ruajt. Fatura %(number)s është gati për printim.",
    # Klinika: receipt, 80mm, A4 and the QR page
    "Receipt": "Fatura",
    "receipt": "fatura",
    "receipts": "faturat",
    "Invoice": "Fatura",
    "Date": "Data",
    "Doctor": "Doktori",
    "Discount": "Zbritje",
    "Paid": "Paguar",
    "Still to pay": "Mbetet për t'u paguar",
    "Not a fiscal invoice: the fiscal invoice is issued separately.":
        "Nuk është faturë tatimore: fatura tatimore lëshohet veçmas.",
    "Thank you!": "Faleminderit!",
    "Print receipt (80mm)": "Printo faturën (80mm)",
    "A4 invoice (PDF)": "Fatura A4 (PDF)",
    "New visit for this patient": "Vizitë e re për këtë pacient",
    "Patient file": "Kartela e pacientit",
    "Change the visit": "Ndrysho vizitën",
    "Print": "Printo",
    "Find us on Google Maps": "Na gjeni në Google Maps",
    "QR link works": "Lidhja e QR funksionon",
    "NIVF of the fiscal invoice": "NIVF i faturës tatimore",
    "From DentalSoft or the fiscal device, if a fiscal invoice was made.":
        "Nga DentalSoft ose arka fiskale, nëse është bërë faturë tatimore.",
    # Settings → Doctors
    "Doctors": "Doktorët",
    "doctors": "doktorët",
    "Picked in Klinika and printed on receipts": "Zgjidhen te Klinika dhe printohen në fatura",
    "The names staff pick in Klinika and see on the receipt. A doctor who left is switched off, never deleted.":
        "Emrat që stafi zgjedh te Klinika dhe sheh në faturë. Një doktor që është larguar çaktivizohet, nuk fshihet kurrë.",
    "Name": "Emri",
    "name": "emri",
    "Active": "Aktiv",
    "active": "aktiv",
    "Order": "Renditja",
    "order": "renditja",
    "Doctors saved.": "Doktorët u ruajtën.",
}
CONTEXT = {}
PLURALS = {}

if __name__ == "__main__":
    spec = importlib.util.spec_from_file_location("it_translations", Path(__file__).parents[1] / "it" / "translations.py")
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    untranslated, unused = tool.run("sq", SQ, CONTEXT, PLURALS, Path(__file__).with_name("LC_MESSAGES") / "django.po")
    print(f"{len(untranslated)} texts are not in Albanian yet (they show in English).")
    if unused:
        print("Translations no longer used:", *sorted(map(str, unused)), sep="\n  ")
