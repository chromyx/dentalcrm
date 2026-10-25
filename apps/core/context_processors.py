from .models import ClinicSettings
from .navigation import NAV, active_slug


def navigation(request):
    if not getattr(request, "user", None) or not request.user.is_authenticated:
        return {}
    return {"nav_items": NAV, "nav_active": active_slug(request)}


def clinic(request):
    return {"clinic": ClinicSettings.get()}
