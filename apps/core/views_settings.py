import io

from django.contrib import messages
from django.contrib.auth.decorators import login_not_required
from PIL import Image
from django.db import transaction
from django.http import FileResponse, Http404
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy
from django.views.decorators.http import require_GET, require_POST

from apps.backups.views import owner_required, staff_member_required
from apps.backups import service as backup_service

from .exchange import from_iliria
from .forms import AppIconForm, ClinicDetailsForm, ExchangeRateForm, LogoForm, PreventivDefaultsForm, WarrantyForm
from .http import next_url, open_stored, served_type
from .models import ClinicModules, ClinicSettings, ExchangeRate, Feedback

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
                row = update(force=True)
            except (RateError, OSError) as exc:
                messages.error(request, _("Could not read the Bank of Albania rate: %(error)s") % {"error": exc})
            else:
                messages.success(request, _("Rate updated: %(rate)s.") % {"rate": row} if row else _("Already up to date."))
            return redirect(f"{reverse('core:settings')}#rate")
        elif section == "rate":
            from .exchange import ILIRIA

            form = ExchangeRateForm(request.POST)
            if form.is_valid():
                rate = form.save(commit=False)
                rate.note = rate.note or f"{ILIRIA}, {timezone.localdate():%d.%m.%Y}"
                rate.save()
                messages.success(request, _("New exchange rate saved. Earlier amounts keep the rate they used."))
                return redirect("core:settings")
            forms["rate"] = form

    return render(request, "core/settings.html", {
        "clinic": clinic,
        "forms": forms,
        "current_rate": ExchangeRate.current(),
        "rate_from_iliria": from_iliria(),
        "rate_history": ExchangeRate.objects.all()[:20],
        "backup_status": backup_service.status(),
        "setup": setup_steps(clinic, request.user),
        "open_notes": Feedback.objects.filter(done_at__isnull=True).count() if request.user.is_superuser else 0,
        "kartela_plan": own_plan(request.user),
    })


@require_POST
def package_seen(request):
    """OK in the "your plan changed" window: seen by this clinic (Owner/Admin only), back to the same page."""
    from apps.people.access import is_admin

    from .models import ClinicPackage

    if is_admin(request.user):
        row = ClinicPackage.objects.filter(pk=1).first()
        if row and row.announced_version < row.config_version:
            row.announced_version = row.config_version
            row.save(update_fields=["announced_version"])
    return redirect(next_url(request, reverse("core:settings")))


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
    included, on = modules.enabled_for(package), modules.enabled()
    name, when = state()
    return {"plan": {"klinika": "Klinika", "pro": "Pro"}[package["plan"]],
            "price": PRICES[package["plan"]] if price is None else price,
            "modules": [MODULES[key] for key in modules.SWITCHES if key in included and key in MODULES],  # no analytics
            "switched_off": [MODULES[key] for key in modules.SWITCHES if key in (included - on) & MODULES.keys()],
            "state": name, "state_date": when,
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
    left = sum(not done for _label, done, _url in steps)
    if user.is_superuser:  # a choice, not something missing: it never keeps or brings back the box by itself
        steps.append((_("Features this clinic uses (optional: all are on)"), ClinicModules.objects.exists(),
                      reverse("core:features")))
    return {"steps": [{"label": label, "done": done, "url": url} for label, done, url in steps], "left": left}


# What each feature is, what switching it off does, and what switching it on does (Settings → Features).
FEATURES = {
    "preventiva": ("📄", gettext_lazy("Quotations made from the price list, sent as a PDF, with the patient's answer."),
                   gettext_lazy("The menu, the tab in the patient file, packages and new quotations close. Quotations already sent "
                                "stay readable as PDFs; drafts are kept."),
                   gettext_lazy("Every quotation and draft is back as it was. Reminders for the reception return too.")),
    "leads": ("📥", gettext_lazy("People who asked for information and are not patients yet."),
              gettext_lazy("People who are only a lead leave every list and search, and the leads pages and Excel close. Patients who "
                           "came from a lead stay as they are."),
              gettext_lazy("Every lead is back in its stage.")),
    "campaigns": ("📈", gettext_lazy("What each campaign cost and how many patients it brought."),
                  gettext_lazy("The Campaigns page closes. The ad spend already recorded is kept."),
                  gettext_lazy("The Campaigns page opens again with everything recorded before.")),
    "meta": ("📣", gettext_lazy("Leads and ad spend fetched from Facebook and Instagram."),
             gettext_lazy("Nothing is fetched from Meta any more. The connection itself is kept."),
             gettext_lazy("If Meta is connected, fetching starts again within minutes. Leads that arrived in between are marked to "
                          "check before contacting.")),
    "travel": ("✈️", gettext_lazy("Flights, hotels and pickups of patients who travel."),
               gettext_lazy("No new flight, hotel or pickup can be added, and they leave the calendar. Those already recorded stay in "
                            "the patient's costs and totals."),
               gettext_lazy("Flights and pickups show in the calendar again, and in Google Calendar if it is connected.")),
    # A3: the clinic's own switches (modules.OWN)
    "lab_mail": ("🧪", gettext_lazy("Scans and bills the lab e-mails, filed on the patient by themselves."),
                 gettext_lazy("The mailbox is no longer read and no transfer is downloaded, also those already waiting. Scans "
                              "already filed stay in the patient's file."),
                 gettext_lazy("The mailbox is read again within minutes, the last 14 days included.")),
    "waitlist": ("⏳", gettext_lazy("Patients who want an earlier time, offered a slot when one is cancelled."),
                 gettext_lazy("The waiting list closes and no offer is made or sent, also those already waiting. The "
                              "patients on it are kept."),
                 gettext_lazy("The waiting list opens again with everyone still on it.")),
    "quote_followups": ("📞", gettext_lazy("Reminders for the reception to call about a sent quotation after 7 and 30 days."),
                        gettext_lazy("The Quotation follow-ups tab closes and no new reminder is made. Those already made are kept."),
                        gettext_lazy("The tab opens again; quotations sent from now on get their reminders.")),
}


@owner_required
def features(request):
    """The Owner chooses what the clinic uses, inside what its package includes. Nothing is saved before a second page
    has said what changes, the features that follow another included."""
    from django.core.exceptions import ValidationError

    from . import modules
    from .plans import MODULES, NEEDS

    labels = {**MODULES, **modules.OWN}

    def row(key):
        icon, about, off, on = FEATURES[key]
        return {"key": key, "label": labels[key], "icon": icon, "about": about, "off": off, "on": on,
                "needs": labels.get(NEEDS.get(key)), "pulled": key in plan["pulled"]}

    plan = modules.resolve(modules.enabled())
    if request.method == "POST":
        wanted = request.POST.getlist("on")
        try:
            if request.POST.get("token") != modules.token() and "confirm" not in request.POST:
                raise ValidationError(_("The features changed meanwhile. Check them again."))
            plan = modules.resolve(wanted)
            if "confirm" in request.POST or (plan["on"] == plan["now"] and not ClinicModules.objects.exists()):
                modules.save_choice(wanted, request.POST.get("token"))
                messages.success(request, _("Features saved."))
                return redirect("core:features")
        except ValidationError as exc:
            messages.error(request, " ".join(exc.messages))
            return redirect("core:features")
        if plan["on"] == plan["now"]:
            messages.info(request, _("Nothing to change: these features are already set like this."))
            return redirect("core:features")
        return render(request, "core/features_review.html", {
            "go_off": [row(k) for k in modules.SWITCHES if k in plan["go_off"]],
            "go_on": [row(k) for k in modules.SWITCHES if k in plan["go_on"]],
            "stay_off": [row(k) for k in modules.SWITCHES if k in plan["pulled"] - plan["go_off"] - plan["go_on"]],
            "on": sorted(plan["on"]), "token": modules.token(), "nav_active": "settings"})
    return render(request, "core/features.html", {
        "rows": [{**row(k), "allowed": k in plan["allowed"], "checked": k in plan["now"]} for k in modules.SWITCHES],
        "menu_hidden": not ClinicSettings.get().international_part and bool({"leads", "campaigns"} & plan["now"]),
        "token": modules.token(), "nav_active": "settings"})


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
