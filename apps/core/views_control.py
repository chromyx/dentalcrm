"""5.2 and 5.3: Kartela's control page (apps/core/control.py)."""

from datetime import date
from functools import wraps
from types import SimpleNamespace

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_not_required
from django.core.exceptions import ValidationError
from django.core.validators import URLValidator
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from apps.backups.views import owner_required

from . import control
from .models import ManagedClinic


def _keyed(view):
    """No login: only `Authorization: Bearer <KARTELA_CONTROL_KEY>`. Anything else (or no key set) is "not found"."""
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not control.authorised(request.headers.get("Authorization")):
            raise Http404
        response = view(request, *args, **kwargs)
        response["Cache-Control"] = "no-store"
        return response
    return login_not_required(csrf_exempt(wrapper))


@_keyed
@require_GET
def control_status(request):
    return JsonResponse(control.copy_status())


@_keyed
@require_POST
def control_paid_until(request):
    value = request.POST.get("paid_until", "").strip()
    try:
        new = date.fromisoformat(value) if value else None
    except ValueError:
        return JsonResponse({"error": "paid_until must be YYYY-MM-DD"}, status=400)
    now = control.set_paid_until(new)
    return JsonResponse({"paid_until": now.isoformat() if now else None})


def operator_required(view):
    """The control page exists only on the operator's copy, and only for its Owner."""
    @owner_required
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not settings.KARTELA_OPERATOR:
            raise Http404
        return view(request, *args, **kwargs)
    return wrapper


@operator_required
def clinics(request):
    if request.method == "POST":  # add a clinic
        name, url, key = (request.POST.get(k, "").strip() for k in ("name", "url", "key"))
        try:
            URLValidator(schemes=["https", "http"])(url)
        except ValidationError:
            url = ""
        if name and url and key:
            control.add_clinic(name, url, key)
            messages.success(request, _("Clinic added."))
            return redirect("core:clinics")
        messages.error(request, _("Write the clinic's name, its address (https://…) and its control key."))
    own = SimpleNamespace(own=True, pk=None, name=_("This copy"), url=request.build_absolute_uri("/").rstrip("/"))
    rows = [(own, control.decorate(control.copy_status())), *control.overview()]
    return render(request, "core/clinics.html", {"rows": rows, "nav_active": "settings",
                                                 "grace_days": settings.PAID_GRACE_DAYS})


@operator_required
@require_POST
def clinic_paid_until(request, pk):
    clinic = get_object_or_404(ManagedClinic, pk=pk, archived_at=None)
    value = request.POST.get("paid_until", "").strip()
    try:
        new = date.fromisoformat(value) if value else None
    except ValueError:
        messages.error(request, _("Choose a date."))
        return redirect("core:clinics")
    try:
        now = control.push_paid_until(clinic, new)
    except control.ControlError as exc:
        messages.error(request, _("%(clinic)s did not take the date: %(reason)s") % {"clinic": clinic.name, "reason": exc})
    else:
        messages.success(request, _("%(clinic)s is now paid until %(date)s.") % {
            "clinic": clinic.name, "date": now.strftime("%d.%m.%Y") if now else "-"})
    return redirect("core:clinics")


@operator_required
@require_POST
def own_paid_until(request):
    """The operator's own copy (DREAM's) on the same page, without a key: its date is set directly."""
    value = request.POST.get("paid_until", "").strip()
    try:
        new = date.fromisoformat(value) if value else None
    except ValueError:
        messages.error(request, _("Choose a date."))
        return redirect("core:clinics")
    now = control.set_paid_until(new)
    messages.success(request, _("%(clinic)s is now paid until %(date)s.") % {
        "clinic": _("This copy"), "date": now.strftime("%d.%m.%Y") if now else "-"})
    return redirect("core:clinics")


@operator_required
@require_POST
def clinic_archive(request, pk):
    clinic = get_object_or_404(ManagedClinic, pk=pk, archived_at=None)
    control.archive_clinic(clinic)
    messages.success(request, _("%(clinic)s is off the control page (its copy keeps running).") % {"clinic": clinic.name})
    return redirect("core:clinics")
