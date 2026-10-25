"""Italian UI texts. Edit here, then run:  docker compose exec web python locale/it/translations.py
It fills django.po (after `makemessages -l it`) and compiles it."""

import re
import subprocess
from pathlib import Path

IT = {
    "Dashboard": "Bacheca",
    "Leads": "Contatti",
    "Patients": "Pazienti",
    "Preventivs": "Preventivi",
    "Appointments": "Appuntamenti",
    "Travel": "Viaggi",
    "Payments and expenses": "Pagamenti e spese",
    "Campaigns and analytics": "Campagne e statistiche",
    "Documents and exports": "Documenti ed esportazioni",
    "Integrations": "Integrazioni",
    "Settings": "Impostazioni",
    "Temporarily locked": "Accesso bloccato temporaneamente",
    "Too many wrong passwords from this device.": "Troppe password errate da questo dispositivo.",
    "Login from here is paused for 30 minutes. Other devices and networks are not affected.":
        "L'accesso da qui è sospeso per 30 minuti. Altri dispositivi e reti non sono interessati.",
    "If you forgot the password, an administrator can reset it with the command in docs/SETUP.md.":
        "Se hai dimenticato la password, un amministratore può reimpostarla con il comando in docs/SETUP.md.",
    "Log in": "Accedi",
    "Log in to the CRM": "Accedi al CRM",
    "Wrong username or password.": "Nome utente o password errati.",
    "Username": "Nome utente",
    "Password": "Password",
    "Change password": "Cambia password",
    "Save new password": "Salva nuova password",
    "Password changed": "Password cambiata",
    "Password changed. Everyone using the shared login needs the new password.":
        "Password cambiata. Chi usa l'accesso condiviso ha bisogno della nuova password.",
    "Back to the CRM": "Torna al CRM",
    "Main menu": "Menu principale",
    "Planned in roadmap step": "Previsto nella fase",
    "Logged in as": "Accesso come",
    "shared login": "accesso condiviso",
    "Log out": "Esci",
    "Open menu": "Apri menu",
    "The CRM is being built step by step": "Il CRM viene costruito passo dopo passo",
    "Menu items marked with a step code (for example A6) are not built yet. They open a page that says when they arrive.":
        "Le voci del menu con un codice di fase (per esempio A6) non sono ancora pronte. Aprono una pagina che indica quando arriveranno.",
    "Next: clinic settings, history of changes, patients, price list and preventivs.":
        "Prossimi passi: impostazioni della clinica, cronologia delle modifiche, pazienti, listino prezzi e preventivi.",
    "System": "Sistema",
    "System check": "Controllo del sistema",
    "Not built yet": "Non ancora disponibile",
    "This section arrives in roadmap step %(step)s.": "Questa sezione arriva nella fase %(step)s.",
    "Nothing here works yet, so no data can be entered or lost on this page.":
        "Qui non funziona ancora nulla, quindi nessun dato può essere inserito o perso in questa pagina.",
    "Everything is running.": "Tutto funziona.",
    "Something is not running. See the red line below.": "Qualcosa non funziona. Vedi la riga rossa qui sotto.",
    "Not working": "Non funziona",
    "Open a test PDF": "Apri un PDF di prova",
    # A4 settings
    "optional": "facoltativo",
    "website": "sito web",
    "Use letters and numbers only.": "Usa solo lettere e numeri.",
    "Choose an image file.": "Scegli un file immagine.",
    "The logo must be smaller than 2 MB.": "Il logo deve essere più piccolo di 2 MB.",
    "This file is not a readable image.": "Questo file non è un'immagine leggibile.",
    "Use a PNG, JPEG or WEBP image.": "Usa un'immagine PNG, JPEG o WEBP.",
    "Use a colour like #967E80.": "Usa un colore come #967E80.",
    "clinic name": "nome della clinica",
    "legal / company name": "ragione sociale",
    "tax number (NIPT)": "codice fiscale (NIPT)",
    "address": "indirizzo",
    "phone": "telefono",
    "email": "email",
    "logo": "logo",
    "default preventiv currency": "valuta predefinita del preventivo",
    "preventiv validity (days)": "validità del preventivo (giorni)",
    "preventiv reference prefix": "prefisso del riferimento",
    "References look like DDC1026-MF: prefix, month and year, patient initials.":
        "I riferimenti sono come DDC1026-MF: prefisso, mese e anno, iniziali del paziente.",
    "suggest 'included services' above (EUR)": "suggerisci 'servizi inclusi' sopra (EUR)",
    "Only a suggestion when building a preventiv. Nothing is added automatically.":
        "Solo un suggerimento durante la creazione del preventivo. Nulla viene aggiunto automaticamente.",
    "PDF header colour": "colore intestazione PDF",
    "PDF section colour": "colore sezioni PDF",
    "PDF total colour": "colore totale PDF",
    "show cents on PDFs": "mostra i centesimi nei PDF",
    "clinic settings": "impostazioni della clinica",
    "lek per 1 euro": "lek per 1 euro",
    "valid from": "valido dal",
    "note": "nota",
    "Clinic details saved.": "Dati della clinica salvati.",
    "Preventiv defaults saved.": "Impostazioni dei preventivi salvate.",
    "Logo uploaded.": "Logo caricato.",
    "Logo removed.": "Logo rimosso.",
    "New exchange rate saved. Earlier amounts keep the rate they used.":
        "Nuovo tasso di cambio salvato. Gli importi precedenti mantengono il tasso usato.",
    "Clinic details": "Dati della clinica",
    "Used on preventivs, PDFs and across the CRM.": "Usati nei preventivi, nei PDF e in tutto il CRM.",
    "Save details": "Salva i dati",
    "Logo": "Logo",
    "Clinic logo": "Logo della clinica",
    "Remove logo": "Rimuovi logo",
    "No logo yet. Preventivs show the clinic name instead.":
        "Nessun logo. I preventivi mostrano invece il nome della clinica.",
    "PNG, JPEG or WEBP, up to 2 MB.": "PNG, JPEG o WEBP, fino a 2 MB.",
    "Upload logo": "Carica logo",
    "Preventiv defaults": "Impostazioni dei preventivi",
    "Save defaults": "Salva impostazioni",
    "Exchange rate EUR → ALL": "Tasso di cambio EUR → ALL",
    "Current rate": "Tasso attuale",
    "since": "dal",
    "No rate yet. Add one before recording amounts in lek.":
        "Nessun tasso. Aggiungine uno prima di registrare importi in lek.",
    "A new rate applies from now on. Amounts already recorded keep the rate they were converted with.":
        "Un nuovo tasso vale da ora in poi. Gli importi già registrati mantengono il tasso con cui sono stati convertiti.",
    "Add new rate": "Aggiungi nuovo tasso",
    "History": "Storico",
    "Coming to Settings later": "In arrivo nelle Impostazioni",
    "Price list and text blocks (A7), custom fields (B3), follow-up rules (D2), Google Calendar, Meta and WhatsApp connections (D4, E1–E4), export options (F1).":
        "Listino e blocchi di testo (A7), campi personalizzati (B3), regole di richiamo (D2), collegamenti Google Calendar, Meta e WhatsApp (D4, E1–E4), opzioni di esportazione (F1).",
    # A5 history, archiving
    "Created": "Creato",
    "Changed": "Modificato",
    "Deleted": "Eliminato",
    "Archived": "Archiviato",
    "Restored": "Ripristinato",
    "Logged in": "Accesso",
    "Logged out": "Uscita",
    "archived": "archiviato",
    "Records are archived, not deleted. Use archive() instead.":
        "I record vengono archiviati, non eliminati. Usa archive().",
    "sample data": "dati di esempio",
    "History of changes": "Cronologia delle modifiche",
    "Every change is recorded automatically and can't be edited or deleted. With the shared login, the history shows the shared account, not which person made the change.":
        "Ogni modifica viene registrata automaticamente e non può essere modificata o eliminata. Con l'accesso condiviso, la cronologia mostra l'account condiviso, non la persona che ha fatto la modifica.",
    "Search record": "Cerca record",
    "Action": "Azione",
    "All actions": "Tutte le azioni",
    "Record type": "Tipo di record",
    "All record types": "Tutti i tipi",
    "From": "Dal",
    "To": "Al",
    "Filter": "Filtra",
    "Nothing recorded for these filters.": "Nessuna registrazione per questi filtri.",
    "Newer": "Più recenti",
    "Page %(n)s of %(total)s": "Pagina %(n)s di %(total)s",
    "Older": "Meno recenti",
    "Every change in the CRM is recorded automatically.": "Ogni modifica nel CRM viene registrata automaticamente.",
    "Open history": "Apri cronologia",
}

PO = Path(__file__).with_name("LC_MESSAGES") / "django.po"
ENTRY = re.compile(r'msgid ((?:"(?:[^"\\]|\\.)*"\s*)+)msgstr ((?:"(?:[^"\\]|\\.)*"\s*)+)')


def join(chunks):
    return "".join(re.findall(r'"((?:[^"\\]|\\.)*)"', chunks)).replace('\\"', '"')


def esc(text):
    return text.replace("\\", "\\\\").replace('"', '\\"')


def fill(match):
    msgid = join(match.group(1))
    if not msgid:
        return match.group(0)  # header entry
    missing.discard(msgid)
    translated = IT.get(msgid)
    if translated is None:
        untranslated.append(msgid)
        return match.group(0)
    return f'msgid {match.group(1)}msgstr "{esc(translated)}"\n\n'


if __name__ == "__main__":
    missing, untranslated = set(IT), []
    text = PO.read_text(encoding="utf-8").replace("#, fuzzy\n", "")
    PO.write_text(ENTRY.sub(fill, text), encoding="utf-8")
    subprocess.run(["python", "manage.py", "compilemessages", "-l", "it", "--ignore=.venv"], check=True)
    if untranslated:
        print("NOT TRANSLATED YET:", *untranslated, sep="\n  ")
    if missing:
        print("Translations no longer used:", *sorted(missing), sep="\n  ")
