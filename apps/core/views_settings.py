import io

from django.contrib import messages
from django.contrib.auth.decorators import login_not_required
from PIL import Image
from django.db import transaction
from django.http import FileResponse, Http404
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy
from django.views.decorators.http import require_GET

from apps.backups.views import staff_member_required
from apps.backups import service as backup_service

from .forms import AppIconForm, ClinicDetailsForm, ExchangeRateForm, LogoForm, PreventivDefaultsForm, WarrantyForm
from .http import open_stored, served_type
from .models import ClinicSettings, ExchangeRate, Feedback

SECTIONS = {
    "details": (ClinicDetailsForm, gettext_lazy("Clinic details saved.")),
    "preventiv": (PreventivDefaultsForm, gettext_lazy("Preventiv defaults saved.")),
    "logo": (LogoForm, gettext_lazy("Logo uploaded.")),
    "icon": (AppIconForm, gettext_lazy("App icon saved. Phones show it the next time the CRM is added to the home screen.")),
    "warranty": (WarrantyForm, gettext_lazy("Warranty PDF saved. New preventiv PDFs end with it.")),
}
FILE_FIELDS = {"logo": "logo", "icon": "app_icon", "warranty": "warranty_pdf"}
OWNER_SECTIONS = {"icon", "icon_remove"}


@staff_member_required
def settings_page(request):
    clinic = ClinicSettings.get()
    forms = {
        "details": ClinicDetailsForm(instance=clinic),
        "preventiv": PreventivDefaultsForm(instance=clinic),
        "logo": LogoForm(instance=clinic),
        "icon": AppIconForm(instance=clinic),
        "warranty": WarrantyForm(instance=clinic),
        "rate": ExchangeRateForm(),
    }

    if request.method == "POST":
        section = request.POST.get("section")
        if section in OWNER_SECTIONS and not request.user.is_superuser:
            raise Http404  # the app icon is the Owner's
        if section in SECTIONS:
            form_class, done = SECTIONS[section]
            field = FILE_FIELDS.get(section)
            old_file = getattr(clinic, field).name if field else None  # read before validation replaces it
            form = form_class(request.POST, request.FILES, instance=clinic)
            if form.is_valid():
                with transaction.atomic():
                    form.save()
                if old_file and old_file != getattr(clinic, field).name:
                    getattr(clinic, field).storage.delete(old_file)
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
        elif section == "icon_remove" and clinic.app_icon:
            name = clinic.app_icon.name
            clinic.app_icon = ""
            clinic.save()
            clinic.app_icon.storage.delete(name)
            messages.success(request, _("App icon removed. The standard icon is used again."))
            return redirect("core:settings")
        elif section == "warranty_remove" and clinic.warranty_pdf:
            name = clinic.warranty_pdf.name
            clinic.warranty_pdf = ""
            clinic.save()
            clinic.warranty_pdf.storage.delete(name)
            messages.success(request, _("Warranty PDF removed. Preventiv PDFs end without it."))
            return redirect(f"{reverse('core:settings')}#warranty")
        elif section == "rate_update":
            from .exchange import RateError, update

            try:
                row = update()
            except (RateError, OSError) as exc:
                messages.error(request, _("Could not read the Bank of Albania rate: %(error)s") % {"error": exc})
            else:
                messages.success(request, _("Rate updated: %(rate)s.") % {"rate": row} if row else _("Already up to date."))
            return redirect(f"{reverse('core:settings')}#rate")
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
        "setup": setup_steps(clinic, request.user),
        "open_notes": Feedback.objects.filter(done_at__isnull=True).count() if request.user.is_superuser else 0,
        "kartela_plan": own_plan(request.user),
    })


def own_plan(user):
    """P2f: this clinic's own Kartela package for its Owner and Admins: plan, modules, its own price and billing state.
    Nothing about any other clinic. None for Staff and for a copy without a plan."""
    from apps.people.access import is_admin

    from . import control, modules
    from .plans import MODULES, PRICES, held
    from .subscription import state

    package = held()
    if not is_admin(user) or package["plan"] not in PRICES:
        return None
    price = package["monthly_price_eur"]
    on = modules.enabled_for(package)
    name, when = state()
    return {"plan": {"klinika": "Klinika", "pro": "Pro"}[package["plan"]],
            "price": PRICES[package["plan"]] if price is None else price,
            "modules": [label for key, label in MODULES.items() if key in on], "state": name, "state_date": when,
            "trial_until": control.trial_until(), "paid_until": control.paid_until()}


def setup_steps(clinic, user):
    """Getting started (a new clinic, plan 2026-12-11 Part 3): what still has to be filled in, each with its link.
    Hidden on the Settings page once everything is done."""
    from apps.accounts.models import User
    from apps.catalogue.models import Service
    from apps.clinic.models import Chair, Doctor

    steps = [
        (_("Clinic name, NIPT, address and phone"), bool(clinic.tax_id and clinic.address and clinic.phone), "#details"),
        (_("Clinic logo"), bool(clinic.logo), "#logo"),
        (_("Chairs"), Chair.objects.filter(active=True).exists(), reverse("clinic:chairs")),
        (_("Doctors"), Doctor.objects.filter(active=True).exists(), reverse("clinic:doctors")),
        (_("Prices in lek for local patients"), Service.objects.filter(price_lek__isnull=False).exists(), reverse("catalogue:services")),
        (_("Euro → lek exchange rate"), ExchangeRate.current() is not None, "#rate"),
    ]
    if user.is_superuser:
        steps.append((_("A login for each person at the clinic"), User.objects.filter(is_active=True).count() > 1,
                      reverse("accounts:users")))
    return {"steps": [{"label": label, "done": done, "url": url} for label, done, url in steps],
            "left": sum(not done for _label, done, _url in steps)}


@login_not_required
@require_GET
def clinic_logo(request):
    """The clinic's logo. Public on purpose, like the app icon: the login page shows it, and a logo is not private."""
    clinic = ClinicSettings.get()
    if not clinic.logo:
        raise Http404
    content_type = served_type(clinic.logo.name)
    response = FileResponse(open_stored(clinic.logo), content_type=content_type,
                            as_attachment=content_type == "application/octet-stream")
    response["Cache-Control"] = "private, max-age=300"
    return response


@staff_member_required
@require_GET
def warranty_pdf(request):
    """The warranty PDF that ends every preventiv, to check it from Settings."""
    clinic = ClinicSettings.get()
    if not clinic.warranty_pdf:
        raise Http404
    return FileResponse(open_stored(clinic.warranty_pdf), content_type="application/pdf")


ICON_SIZES = {32, 180, 192, 512}


@login_not_required
@require_GET
def app_icon(request, size):
    """The app icon for browser tabs and phone home screens. Public on purpose: browsers fetch it before login,
    and an icon shows nothing private. Falls back to the standard icon when none is uploaded."""
    from django.contrib.staticfiles import finders
    from django.http import HttpResponse

    if size not in ICON_SIZES:
        raise Http404
    clinic = ClinicSettings.get()
    if clinic.app_icon:
        with clinic.app_icon.open("rb") as f, Image.open(f) as img:
            img = img.convert("RGBA").resize((size, size), Image.LANCZOS)
            buf = io.BytesIO()
            img.save(buf, "PNG", optimize=True)
        data = buf.getvalue()
    else:
        with open(finders.find("icons/icon-512.png" if size > 192 else "icons/icon-192.png"), "rb") as f:
            data = f.read()
    response = HttpResponse(data, content_type="image/png")
    response["Cache-Control"] = "public, max-age=3600"
    return response
