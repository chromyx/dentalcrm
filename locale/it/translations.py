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
