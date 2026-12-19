"""P2c: which modules this copy uses: what its package allows (plans.held, checked by plans.effective) minus what the
clinic's Owner switched off (ClinicModules, Settings → Features). Both are kept apart; neither changes the other.

Klinika (the core: patients, visits, Klinika, calendar, finances, doctors, documents, users, backups) is always on.
A copy with no plan (no package received and no KARTELA_PLAN) is a legacy copy: every module stays on, as before.
Switching a module off hides and blocks it; nothing is deleted, and switching it on again shows everything back."""

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils.translation import gettext_lazy as _

MODULE = "module"  # tells the 403 page to say "not in this clinic's plan"
SWITCHED_OFF = "switched-off"  # in the plan, but the clinic's Owner switched it off

# A3: the clinic's own switches. In every package (no plan sells them), on until the Owner switches one off.
OWN = {"lab_mail": _("Lab mailbox"), "waitlist": _("Waiting list"), "quote_followups": _("Quotation follow-ups")}
# What the Owner can switch. "analytics" is not offered: it has no page or report yet, so a switch would do nothing.
SWITCHES = ("preventiva", "leads", "campaigns", "meta", "travel", *OWN)

# A page's view name, or its whole namespace, and the module it belongs to. A page not listed is core: always open.
PAGES = {
    "quotations": "preventiva",  # every preventiv page and PDF
    "people:lead_list": "leads",
    "people:lead_board": "leads",
    "people:lead_excel": "leads",  # the leads export
    "people:lead_create": "leads",
    "people:lead_convert": "leads",
    "people:lead_stage": "leads",
    "people:remove_as_patient": "leads",  # makes them a lead again: they would disappear while Leads is off
    "catalogue:packages": "preventiva",  # packages only fill in a preventiv
    "catalogue:package_new": "preventiva",
    "catalogue:package_edit": "preventiva",
    "catalogue:package_archive": "preventiva",
    "marketing:campaigns": "campaigns",
    "marketing:spend_new": "campaigns",
    "marketing:spend_edit": "campaigns",
    "marketing:spend_delete": "campaigns",
    "marketing:meta": "meta",
    "visits:plan_line": "preventiva",  # "+ Next visit" from an accepted preventiv's treatment plan
    "visits:plan": "preventiva",  # visits planned from a preventiv
    "clinic:lab": "lab_mail",  # Settings → Lab mailbox (scans already filed stay in Lab scans and the patient's file)
    "clinic:waitlist": "waitlist",
    "clinic:wait_decide": "waitlist",
    "clinic:quote_queue": "quote_followups",
    "clinic:quote_action": "quote_followups",
}
# History stays readable: a preventiv already sent keeps its stored PDF open (GET only) while Preventiva is off, like
# any other document in the patient's file. Drafts, the builder, lists and every change stay blocked.
HISTORY = {"quotations:pdf", "quotations:pdf_file"}
# "analytics": no page of its own exists yet; campaign figures belong to Campaigns. Nothing to block today.
NAV = {"leads": "leads", "quotations": "preventiva", "campaigns": "campaigns"}  # menu slug → module


def enabled():
    """The set of modules switched on here: in the package, not switched off by the Owner, and with what they need on."""
    from .models import ClinicModules
    from .plans import NEEDS, held

    on = enabled_for(held())
    off = ClinicModules.objects.filter(pk=1).values_list("off", flat=True).first()
    on -= set(off or ())
    return frozenset(m for m in on if NEEDS.get(m, m) in on)


def enabled_for(package):
    """The modules a package switches on (legacy copy without a plan: all; unknown plan: none), and always OWN."""
    from .plans import MODULES, PRICES, effective

    if not package["plan"]:
        return frozenset(MODULES).union(OWN)  # legacy copy: no plan, everything as before
    if package["plan"] not in PRICES:
        return frozenset(OWN)
    try:
        return frozenset(effective(package["plan"], package["module_overrides"])).union(OWN)
    except ValidationError:  # a received package is checked on receipt; never crash a page over it: plan defaults
        return frozenset(effective(package["plan"], {})).union(OWN)


def on(name):
    return name in enabled()


def missed(name, moment):
    """Was this module off at that moment (in the package or by the Owner) and is it on again? Work from such a gap that
    arrives now (a Meta lead) is flagged for review, never treated as new or sent again (P2f)."""
    from datetime import datetime

    from .models import ClinicModules, ClinicPackage

    if not on(name):
        return False
    for model in (ClinicPackage, ClinicModules):
        change = (model.objects.filter(pk=1).values_list("module_changes", flat=True).first() or {}).get(name, {})
        if change.get("off_at") and change.get("on_at") and (
                datetime.fromisoformat(change["off_at"]) <= moment < datetime.fromisoformat(change["on_at"])):
            return True
    return False


def refusal(name):
    """Why a module that is off is off, for the 403 page (one whose parent the package lacks: not in the plan)."""
    from .plans import NEEDS, held

    allowed = enabled_for(held())
    return SWITCHED_OFF if name in allowed and NEEDS.get(name, name) in allowed else MODULE


def require(name):
    if not on(name):
        raise PermissionDenied(refusal(name))


# ---- Settings → Features: the Owner's choice --------------------------------------------------------------------

def token():
    """What the page was made from: the Owner's choice and the package. Either one changing makes the page old."""
    from .models import ClinicModules
    from .plans import held

    version = ClinicModules.objects.filter(pk=1).values_list("version", flat=True).first() or 0
    return f"{version}.{held()['config_version']}"


def resolve(wanted):
    """What really switches when the Owner asks for exactly `wanted`, with `pulled` the ones that follow another:
    switching Leads off takes Campaigns and Meta along, switching one of them on brings Leads."""
    from .plans import NEEDS, held

    allowed = enabled_for(held()) & set(SWITCHES)
    now = enabled() & set(SWITCHES)
    wanted = set(wanted) & allowed
    on = set(wanted)
    for child, parent in NEEDS.items():
        if child in on and parent not in on:
            if parent in now:  # the parent is being switched off on purpose: that wins
                on.discard(child)
            else:
                on.add(parent)
    return {"allowed": allowed, "now": now, "on": on, "go_on": on - now, "go_off": now - on, "pulled": on ^ wanted}


@transaction.atomic
def save_choice(wanted, seen):
    """Save the Owner's choice, made on a page with token() == seen. ValidationError when the package or another save
    changed it meanwhile (the same choice saved twice is fine). Only switches: no connection, message setting or queued
    message is touched, so nothing starts being sent."""
    from apps.audit import recorder

    from .models import ClinicModules
    from .plans import _note_module_changes

    with recorder.system():  # the empty row is not a change anyone made
        ClinicModules.objects.get_or_create(pk=1)
    row = ClinicModules.objects.select_for_update().get(pk=1)
    plan = resolve(wanted)
    if token() != seen:
        if row.version and plan["on"] == plan["now"]:
            return row  # the same press twice
        raise ValidationError(_("The features changed meanwhile. Check them again."))
    _note_module_changes(row, plan["now"], plan["on"])
    row.off = sorted((set(row.off) - plan["allowed"]) | (plan["allowed"] - plan["on"]))
    row.version += 1
    row.save()
    return row


def module_of(match):
    return PAGES.get(match.view_name) or PAGES.get(match.namespace)


class ModuleMiddleware:
    """The server check: a page of a module that is off answers 403 (not in the plan, or switched off by the clinic), for
    every role and every method (GET, POST, PDF, export). Placed after login: a logged-out visitor goes to log in."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_view(self, request, view, args, kwargs):
        match = request.resolver_match
        name = match and module_of(match)
        if name and not on(name) and not _history(request, match):
            raise PermissionDenied(refusal(name))


def _history(request, match):
    """A sent preventiv's stored PDF, read only."""
    if match.view_name not in HISTORY or request.method != "GET":
        return False
    from apps.quotations.models import QuotationVersion

    return QuotationVersion.objects.filter(pk=match.kwargs.get("pk"), locked_at__isnull=False).exclude(pdf="").exists()
