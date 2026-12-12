"""5.2 and 5.3: Kartela's control page (apps/core/control.py)."""

from datetime import date
from functools import wraps

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_not_required
from django.core import signing
from django.core.exceptions import ValidationError
from django.core.validators import URLValidator
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from . import control, plans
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


@_keyed
@require_POST
def control_package(request):
    """P2b: receive the operator's package. "enforced" stays false: P2c (apps/core/modules.py) enforces it only in part."""
    try:
        status, held = plans.receive(plans.parse(request.POST))
    except ValidationError:
        return JsonResponse({"error": "invalid package"}, status=400)
    except plans.Refused as exc:
        return JsonResponse({"error": exc.reason, **plans.as_json(exc.held)}, status=409)
    return JsonResponse({"status": status, "enforced": False, **plans.as_json(held)})


def operator_required(view):
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not control.is_operator(request.user):
            raise Http404
        return view(request, *args, **kwargs)
    return wrapper


@operator_required
def clinics(request):
    if request.method == "POST":  # add a clinic
        name, url, key = (request.POST.get(k, "").strip() for k in ("name", "url", "key"))
        try:
            URLValidator(schemes=["https"])(url)
            from urllib.parse import urlsplit
            parts = urlsplit(url)
            if parts.username is not None or parts.path not in ("", "/") or parts.query or parts.fragment:
                raise ValidationError("Invalid origin")
        except ValidationError:
            url = ""
        plan = request.POST.get("plan", "")
        if 0 < len(name) <= 100 and 0 < len(url) <= 200 and key and plan in ("klinika", "pro"):
            control.add_clinic(name, url, key, plan)
            messages.success(request, _("Clinic added."))
            return redirect("core:clinics")
        messages.error(request, _("Write the clinic's name, its address (https://…) and its control key."))
    rows = control.overview()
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
def clinic_archive(request, pk):
    clinic = get_object_or_404(ManagedClinic, pk=pk, archived_at=None)
    control.archive_clinic(clinic)
    messages.success(request, _("%(clinic)s is off the control page (its copy keeps running).") % {"clinic": clinic.name})
    return redirect("core:clinics")


@operator_required
@require_POST
def clinic_package_sync(request, pk):
    """P2b: send (or send again) the requested package; acknowledged only on a matching answer."""
    try:
        clinic = plans.sync(pk)
    except ManagedClinic.DoesNotExist:
        raise Http404
    except control.ControlError as exc:
        name = ManagedClinic.objects.filter(pk=pk).values_list("name", flat=True).first()
        messages.error(request, _("%(clinic)s did not confirm the package, it stays pending: %(reason)s") % {
            "clinic": name, "reason": exc})
    else:
        messages.success(request, _("%(clinic)s received package v%(version)s. Access may change immediately.") % {
            "clinic": clinic.name, "version": clinic.acknowledged_version})
    return redirect("core:clinics")


@operator_required
def clinic_package(request, pk):
    clinic = get_object_or_404(ManagedClinic, pk=pk, archived_at=None)
    salt = f"package:{pk}:{request.user.pk}"
    context = {"clinic": clinic}
    data = request.POST if request.method == "POST" else None
    if data is not None and "confirm" in data:
        try:
            payload = signing.loads(data["confirm"], salt=salt, max_age=900)
            plans.save_request(pk, **payload)
        except (signing.BadSignature, ValidationError, ManagedClinic.DoesNotExist):
            messages.error(request, _("The package changed. Review it again."))
        else:
            messages.success(request, _("Package request saved. No charge was made."))
        return redirect("core:clinics")
    if data is not None and "reset" in data:
        data = {"plan": data.get("plan"), "version": data.get("version")}
    form = plans.PackageForm(data, clinic=clinic)
    if form.is_valid():
        values = form.cleaned_data
        if values["version"] != clinic.config_version:
            form.add_error(None, _("The package changed. Review it again."))
        else:
            old = plans.effective(clinic.plan, clinic.module_overrides) if clinic.plan else set()
            enabled = values["enabled"]
            price = values["price"]
            payload = {"plan": values["plan"], "version": values["version"], "overrides": values["overrides"],
                       "price": str(price) if price is not None else None}
            context.update(token=signing.dumps(payload, salt=salt),
                           price=price if price is not None else plans.PRICES[values["plan"]],
                           plan=dict(form.fields["plan"].choices)[values["plan"]].split(" · ")[0],
                           enabled=[label for key, label in plans.MODULES.items() if key in enabled],
                           removed=[label for key, label in plans.MODULES.items() if key in old - enabled])
    return render(request, "core/package.html", {**context, "form": form})
