from django.conf import settings

from .models import ClinicSettings
from .navigation import NAV, active_slug


def navigation(request):
    if not getattr(request, "user", None) or not request.user.is_authenticated:
        return {}
    return {"nav_items": NAV, "nav_active": active_slug(request)}


def clinic(request):
    return {"clinic": ClinicSettings.get(), "asset_version": _asset_version(), "developer": settings.DEVELOPER}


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
