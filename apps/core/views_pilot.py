"""Stage 4, pilot support: note to Kartela (4.1), usage (4.2), what's new (4.4)."""

from django.contrib import messages
from django.shortcuts import redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from apps.backups.views import owner_required

from .models import Feedback
from .services import pilot
from .whats_new import NEWS


def _safe_page(request, value):
    value = (value or "").strip()
    return value if value.startswith("/") and url_has_allowed_host_and_scheme(value, {request.get_host()}) else ""


def feedback(request):
    """Anyone logged in: a note to Kartela about the page they were on (a problem, an odd word, a wish)."""
    page = _safe_page(request, request.POST.get("page") or request.GET.get("from"))
    if request.method == "POST":
        text = request.POST.get("text", "").strip()
        if text:
            pilot.save_feedback(request.user, text, page)
            messages.success(request, _("Thank you: the note went to Kartela. We answer within the working day."))
            return redirect(page or "core:home")
        messages.error(request, _("Write the note first."))
    return render(request, "core/feedback.html", {"page": page, "nav_active": "settings"})


@owner_required
def feedback_list(request):
    return render(request, "core/feedback_list.html", {"notes": Feedback.objects.select_related("user")[:200],
                                                       "nav_active": "settings"})


@owner_required
@require_POST
def feedback_done(request, pk):
    note = Feedback.objects.filter(pk=pk).first()
    if note:
        note.done_at = None if note.done_at else timezone.now()
        note.save(update_fields=["done_at"])
    return redirect("core:feedback_list")


@owner_required
def usage(request):
    return render(request, "core/usage.html", {"weeks": pilot.weekly_usage(), "users": pilot.last_seen(),
                                               "nav_active": "settings"})


def whats_new(request):
    return render(request, "core/whats_new.html", {"news": NEWS, "nav_active": "settings"})
