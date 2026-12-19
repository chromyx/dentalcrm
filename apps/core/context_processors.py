from decimal import Decimal

from django.conf import settings
from django.utils.functional import SimpleLazyObject

from .models import ClinicSettings
from .navigation import HELP, NAV, active_slug


def navigation(request):
    if not getattr(request, "user", None) or not request.user.is_authenticated:
        return {}
    from apps.people.access import is_admin

    admin = is_admin(request.user)
    items = NAV if admin else [item for item in NAV if item.slug in STAFF_SLUGS]
    international = ClinicSettings.get().international_part
    if not international:
        # shortcut: only the menu changes, old links still open; block the pages too if a clinic asks
        items = [item for item in items if item.slug not in INTERNATIONAL_SLUGS]
    from . import modules as plan_modules
    from .plans import MODULES

    enabled = plan_modules.enabled()  # P2c: the plan's modules; their pages are blocked by modules.ModuleMiddleware
    items = [item for item in items if item.slug not in plan_modules.NAV or plan_modules.NAV[item.slug] in enabled]
    from .subscription import status

    slug = active_slug(request)
    billing, billing_date = status()
    billing = billing if (billing != "due" or request.user.is_superuser) and (admin or billing == "paused") else None
    return {"nav_items": items, "nav_active": slug, "nav_counts": SimpleLazyObject(_counts),
            "is_admin": admin, "international_part": international, "page_help": HELP.get(slug),
            "modules": {name: name in enabled for name in (*MODULES, *plan_modules.OWN)},
            "billing": billing, "billing_date": billing_date,
            "pay": _pay(admin) if billing in ("overdue", "paused") else None,
            "support_until": getattr(request, "support_until", None),  # A1: the "Leave support" bar
            "package_news": _package_news(request) if admin else None}


def _pay(admin):
    """How the clinic pays Kartela by bank transfer (owner, 2026-12-18): the window that opens on a paused copy, and
    behind "How to pay" once the subscription has ended. The amount only for Owner/Admin, like the plan card."""
    from .plans import PRICES, held

    package = held()
    amount = package["monthly_price_eur"] or PRICES.get(package["plan"])
    # PayPal (owner, 2026-12-19): one payment link per monthly price, "39=<link> 79=<link>"; card or PayPal, no account
    # needed. Only Owner/Admin get it (the link shows the price); a price with no link = no button, never a wrong amount.
    links = [pair.split("=", 1) for pair in settings.KARTELA_BANK.get("paypal", "").split() if "=" in pair]
    paypal_url = admin and next((url for price, url in links if price.replace(".", "", 1).isdigit()
                                 and Decimal(price) == amount), None)
    return {**settings.KARTELA_BANK, "amount": amount if admin else None, "paypal_url": paypal_url,
            "reference": f"Kartela {ClinicSettings.get().name}"}


def _package_news(request):
    """A new package from Kartela that this clinic's Owner/Admin has not seen yet: shown once in a window
    (owner, 2026-12-17), closed for everyone with OK (core:package_seen)."""
    from .models import ClinicPackage
    from .views_settings import own_plan

    row = ClinicPackage.objects.filter(pk=1).only("config_version", "announced_version").first()
    if not row or row.config_version <= row.announced_version:
        return None
    return own_plan(request.user)


INTERNATIONAL_SLUGS = {"leads", "campaigns"}  # the part a local-only clinic switches off (plan 2026-12-11, D7)
# Staff: Klinika, patients, preventivi, the calendar, and Finances opens only a doctor's own money with their code
# (owner, 2026-12-11).
STAFF_SLUGS = {"clinic", "patients", "quotations", "finance", "calendar"}


def _counts():
    """Small counters in the side menu: follow-ups due today or overdue, and new leads nobody has contacted yet.
    Called lazily by the template, so pages without the menu pay nothing."""
    from django.utils import timezone

    from apps.people.access import leads_if_on
    from apps.people.models import FollowUp, Lead

    return {
        "dashboard": leads_if_on(FollowUp.objects.filter(status=FollowUp.Status.OPEN, due_on__lte=timezone.localdate(),
                                                         person__owner_only=False), "person__").count(),
        "leads": Lead.objects.filter(stage=Lead.Stage.NEW, converted_at__isnull=True, person__last_contacted_at__isnull=True,
                                     is_old=False).count(),
    }


def clinic(request):
    return {"clinic": ClinicSettings.get(), "asset_version": _asset_version(), "developer": settings.DEVELOPER,
            "idle_seconds": settings.SESSION_COOKIE_AGE, "is_local": settings.DEBUG}


def _asset_version():
    """In development the stylesheet and script links change whenever a file changes, so browsers never show a stale design.
    On the live server file names already carry a fingerprint (ManifestStaticFilesStorage)."""
    if not settings.DEBUG:
        return ""
    files = [settings.BASE_DIR / "static" / "css" / "app.css", *(settings.BASE_DIR / "static" / "js").glob("*.js")]
    try:
        return str(int(max(f.stat().st_mtime for f in files)))
    except (OSError, ValueError):
        return ""
