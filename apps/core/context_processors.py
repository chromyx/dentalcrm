from django.conf import settings
from django.utils.functional import SimpleLazyObject

from .models import ClinicSettings
from .navigation import NAV, active_slug


def navigation(request):
    if not getattr(request, "user", None) or not request.user.is_authenticated:
        return {}
    return {"nav_items": NAV, "nav_active": active_slug(request), "nav_counts": SimpleLazyObject(_counts)}


def _counts():
    """Small counters in the side menu: follow-ups due today or overdue, and new leads nobody has contacted yet.
    Called lazily by the template, so pages without the menu pay nothing."""
    from django.utils import timezone

    from apps.people.models import FollowUp, Lead

    return {
        "dashboard": FollowUp.objects.filter(status=FollowUp.Status.OPEN, due_on__lte=timezone.localdate(),
                                             person__owner_only=False).count(),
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
