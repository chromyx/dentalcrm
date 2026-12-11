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
