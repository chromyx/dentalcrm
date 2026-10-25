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
    NavItem("dashboard", _("Today"), "core:home"),
    NavItem("leads", _("Leads"), "people:lead_list"),
    NavItem("patients", _("Patients"), "people:patient_list"),
    NavItem("quotations", _("Preventivs"), "quotations:list"),
    NavItem("appointments", _("Appointments"), "", "D1"),
    NavItem("travel", _("Travel"), "", "D3"),
    NavItem("finance", _("Payments and expenses"), "", "C1"),
    NavItem("campaigns", _("Campaigns and analytics"), "", "E3"),
    NavItem("documents", _("Documents and exports"), "", "F1"),
    NavItem("integrations", _("Integrations"), "", "E1"),
    NavItem("settings", _("Settings"), "core:settings"),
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
    if match.namespace in ("audit", "catalogue", "backups"):
        return "settings"
    if match.namespace == "people":
        if match.url_name == "search":
            return ""
        return "leads" if match.url_name.startswith("lead") else "patients"
    for item in NAV:
        if not item.planned_step and item.url_name == match.view_name:
            return item.slug
    return ""
