"""The main menu (spec §5). Sections not built yet open an honest "coming in step X" page."""

from dataclasses import dataclass

from django.urls import reverse
from django.utils.translation import gettext_lazy as _


@dataclass(frozen=True)
class NavItem:
    slug: str
    label: str
    url_name: str
    planned_step: str = ""  # roadmap step that builds this section; empty once it exists

    @property
    def url(self):
        if self.planned_step:
            return reverse("core:section", args=[self.slug])
        return reverse(self.url_name)


NAV = [
    NavItem("clinic", "Klinika", "clinic:home"),  # first: local patients and receipts (owner, 2026-12-09); one name in every language
    NavItem("dashboard", _("Today"), "core:home"),
    NavItem("leads", _("Leads"), "people:lead_board"),  # computer: the board first; the phone's bottom bar opens the list
    NavItem("patients", _("Patients"), "people:patient_list"),
    NavItem("quotations", _("Preventivi"), "quotations:list"),
    NavItem("finance", _("Finances"), "finance:overview"),
    NavItem("calendar", _("Calendar"), "visits:calendar"),
    NavItem("campaigns", _("Campaigns"), "marketing:campaigns"),
    NavItem("settings", _("Settings"), "core:settings"),  # integrations (E1) and exports (F1) will live in Settings
]

PLANNED = {item.slug: item for item in NAV if item.planned_step}


def active_slug(request):
    match = request.resolver_match
    if match is None:
        return ""
    if match.view_name == "core:section":
        return match.kwargs.get("slug", "")
    if match.namespace == "quotations":
        return "quotations"
    if match.namespace == "visits" and match.url_name in ("calendar", "book"):
        return "calendar"
    if match.namespace == "clinic":
        return "settings" if match.url_name == "doctors" else "clinic"
    if match.namespace == "finance":
        return "finance"
    if match.namespace == "gcal":
        return "settings"
    if match.namespace == "marketing":
        return "settings" if match.url_name == "meta" else "campaigns"
    if match.namespace in ("audit", "catalogue", "backups", "accounts"):
        return "settings"
    if match.namespace == "people":
        if match.url_name == "search":
            return ""
        return "leads" if match.url_name.startswith("lead") else "patients"
    for item in NAV:
        if not item.planned_step and item.url_name == match.view_name:
            return item.slug
    return ""


# 3.3: the "?" at the top of every page, one short help per menu section (in the user's language).
HELP = {
    "clinic": _("Klinika is for patients who walk in. Press “+ New patient”, choose the doctor, tap the treatments, write "
                "what they paid and Save: the receipt prints at once. A patient who came before: search the name, then "
                "“New visit for this patient”."),
    "dashboard": _("Today shows what needs you today: the day's schedule, follow-ups that are due and preventivi waiting "
                   "for an answer. Red tiles need attention first."),
    "leads": _("Leads are people who asked for information and are not patients yet. Call or write, then log the "
               "contact; drag a card to change its stage. “Make patient” keeps everything."),
    "patients": _("Every patient file has six tabs: Overview, Preventivi, Visits, Money, Documents and Details. Notes on "
                  "the right are always visible. Search by name or phone."),
    "quotations": _("A preventiv is built from the price list: add treatments and teeth, a discount if any, then Save. "
                    "“Save and mark as sent” locks it and keeps the PDF; a change later makes a new version and keeps the old one."),
    "finance": _("Finances shows the money of a period: what patients paid, what they still owe and the clinic's costs. "
                 "Doctors shows what each doctor earned and was paid."),
    "calendar": _("The week's visits and appointments. “+” on a day books one; drag an appointment to another day to "
                  "move it; click a day's title to see one column per doctor and print it."),
    "campaigns": _("Meta campaigns: how many leads each brought, what they cost and how many became patients."),
    "settings": _("Clinic details, doctors, price list, users and backups. Start with “Getting started”: it lists what is "
                  "still missing."),
}
