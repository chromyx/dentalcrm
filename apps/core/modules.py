"""P2c: which modules this copy may use, from the package it holds (plans.held, checked by plans.effective).

Klinika (the core: patients, visits, Klinika, calendar, finances, doctors, documents, users, backups) is always on.
A copy with no plan (no package received and no KARTELA_PLAN) is a legacy copy: every module stays on, as before.
Switching a module off hides and blocks it; nothing is deleted, and switching it on again shows everything back."""

from django.core.exceptions import PermissionDenied, ValidationError

MODULE = "module"  # tells the 403 page to say "not in this clinic's plan"

# A page's view name, or its whole namespace, and the module it belongs to. A page not listed is core: always open.
PAGES = {
    "quotations": "preventiva",  # every preventiv page and PDF
    "people:lead_list": "leads",
    "people:lead_board": "leads",
    "people:lead_excel": "leads",  # the leads export
    "people:lead_create": "leads",
    "people:lead_convert": "leads",
    "people:lead_stage": "leads",
    "marketing:campaigns": "campaigns",
    "marketing:spend_new": "campaigns",
    "marketing:spend_edit": "campaigns",
    "marketing:spend_delete": "campaigns",
    "marketing:meta": "meta",
}
NAV = {"leads": "leads", "quotations": "preventiva", "campaigns": "campaigns"}  # menu slug → module


def enabled():
    """The set of modules switched on here."""
    from .plans import MODULES, PRICES, effective, held

    package = held()
    if not package["plan"]:
        return frozenset(MODULES)  # legacy copy: no plan, everything as before
    if package["plan"] not in PRICES:
        return frozenset()
    try:
        return frozenset(effective(package["plan"], package["module_overrides"]))
    except ValidationError:  # a received package is checked on receipt; never crash a page over it: plan defaults
        return frozenset(effective(package["plan"], {}))


def on(name):
    return name in enabled()


def require(name):
    if not on(name):
        raise PermissionDenied(MODULE)


def module_of(match):
    return PAGES.get(match.view_name) or PAGES.get(match.namespace)


class ModuleMiddleware:
    """The server check: a page of a module that is off answers 403 "not in this clinic's plan", for every role and
    every method (GET, POST, PDF, export). Placed after login, so a logged-out visitor still goes to the login page."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_view(self, request, view, args, kwargs):
        match = request.resolver_match
        name = match and module_of(match)
        if name:
            require(name)
