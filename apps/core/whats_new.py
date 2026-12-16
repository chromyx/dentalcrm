"""4.4 (pilot support): what changed in the program, in plain words, newest first. Shown on Settings → What's new.
Add one line for every change a clinic will notice (date, text in English; Italian and Albanian in locale/)."""

from datetime import date

from django.utils.translation import gettext_lazy as _

NEWS = [
    (date(2026, 12, 16), _("Settings → Features: the Owner switches off what the clinic does not use (quotations, leads, campaigns, Meta, travel). Nothing is deleted.")),
    (date(2026, 12, 12), _("Write a note to Kartela from any page: the link “Note to Kartela” is under your name in the menu.")),
    (date(2026, 12, 12), _("A “?” at the top of every page with a short help for that page.")),
    (date(2026, 12, 12), _("Calendar: drag an appointment to another day; click a day's title for one column per doctor, and print it.")),
    (date(2026, 12, 12), _("Visits tab: the treatment plan of the accepted preventiv, ticked as visits are done, with “+ Next visit”.")),
    (date(2026, 12, 12), _("Finances → Doctors: each doctor's monthly statement as a PDF.")),
    (date(2026, 12, 12), _("Import patients takes what patients still owed in the old program (columns balance and currency).")),
]
