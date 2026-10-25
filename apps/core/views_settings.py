from django.contrib import messages
from django.db import transaction
from django.http import FileResponse, Http404
from django.shortcuts import redirect, render
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy
from django.views.decorators.http import require_GET

from apps.backups import service as backup_service

from .forms import ClinicDetailsForm, ExchangeRateForm, LogoForm, PreventivDefaultsForm
from .models import ClinicSettings, ExchangeRate

SECTIONS = {
    "details": (ClinicDetailsForm, gettext_lazy("Clinic details saved.")),
    "preventiv": (PreventivDefaultsForm, gettext_lazy("Preventiv defaults saved.")),
    "logo": (LogoForm, gettext_lazy("Logo uploaded.")),
}


def settings_page(request):
    clinic = ClinicSettings.get()
    forms = {
        "details": ClinicDetailsForm(instance=clinic),
        "preventiv": PreventivDefaultsForm(instance=clinic),
        "logo": LogoForm(instance=clinic),
        "rate": ExchangeRateForm(),
    }

    if request.method == "POST":
        section = request.POST.get("section")
        if section in SECTIONS:
            form_class, done = SECTIONS[section]
            old_logo = clinic.logo.name if section == "logo" else None  # read before validation replaces it
            form = form_class(request.POST, request.FILES, instance=clinic)
            if form.is_valid():
                with transaction.atomic():
                    form.save()
                if old_logo and old_logo != clinic.logo.name:
                    clinic.logo.storage.delete(old_logo)
                messages.success(request, done)
                return redirect("core:settings")
            forms[section] = form
        elif section == "logo_remove" and clinic.logo:
            name = clinic.logo.name
            clinic.logo = ""
            clinic.save()
            clinic.logo.storage.delete(name)
            messages.success(request, _("Logo removed."))
            return redirect("core:settings")
        elif section == "rate":
            form = ExchangeRateForm(request.POST)
            if form.is_valid():
                form.save()
                messages.success(request, _("New exchange rate saved. Earlier amounts keep the rate they used."))
                return redirect("core:settings")
            forms["rate"] = form

    return render(request, "core/settings.html", {
        "clinic": clinic,
        "forms": forms,
        "current_rate": ExchangeRate.current(),
        "rate_history": ExchangeRate.objects.all()[:20],
        "backup_status": backup_service.status(),
    })


@require_GET
def clinic_logo(request):
    """Serves the logo only to logged-in users (login is enforced by middleware)."""
    clinic = ClinicSettings.get()
    if not clinic.logo:
        raise Http404
    response = FileResponse(clinic.logo.open("rb"))
    response["Cache-Control"] = "private, max-age=300"
    return response
