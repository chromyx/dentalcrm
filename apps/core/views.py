from django.conf import settings
from django.contrib.auth.decorators import login_not_required
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import render

from .navigation import PLANNED
from .services import system_check


def _require_dev_or_staff(request):
    # Login is already required by middleware. On the live server, only the Owner sees system details.
    if not (settings.DEBUG or request.user.is_owner):
        raise Http404


def _require_owner(request):
    # Every download (all data, a patient's ZIP) is the Owner's, on this computer too.
    if not request.user.is_owner:
        raise Http404


def home(request):
    from django.shortcuts import redirect

    from apps.people.access import is_admin
    from apps.people.views_work import today

    from apps.clinic.models import doctor_of

    if is_admin(request.user):
        return today(request)
    return redirect("visits:calendar" if doctor_of(request.user) else "clinic:home")  # Staff work in Klinika, doctors start on their day


def alive(request):
    """The open page says "still here" (keeps the session alive while someone works) and learns who else is on it."""
    from .live import here

    if request.method != "POST":
        raise Http404
    spot = request.POST.get("spot", "")[:80]
    return JsonResponse({"others": here(request, spot) if spot else []})


def section(request, slug):
    item = PLANNED.get(slug)
    if item is None:
        raise Http404
    return render(request, "core/section_planned.html", {"item": item})


@login_not_required
def health(request):
    """Minimal public check for the hosting provider. Reveals nothing beyond up/down."""
    ok = system_check.check_database().ok
    return JsonResponse({"status": "ok" if ok else "error"}, status=200 if ok else 503)


@login_not_required
def manifest(request):
    """Lets phones install the CRM on the home screen. Contains no patient data."""
    return render(request, "core/manifest.webmanifest", content_type="application/manifest+json")


def system_check_page(request):
    _require_dev_or_staff(request)
    results = system_check.run_all()
    return render(
        request,
        "core/system_check.html",
        {"results": results, "all_ok": all(r.ok for r in results)},
    )


def ui_kit(request):
    """Every building block of the Kartela interface on one page (KT12), to keep screens alike. Not in any menu."""
    _require_dev_or_staff(request)
    return render(request, "core/ui_kit.html", {"colours": [
        ("--kt-navy", "#0F1D2E"), ("--kt-rose", "#C4A3A3"), ("--brand", "#1C3654"), ("--muted", "#4D5B6C"),
        ("--line", "#DFE3E8"), ("--bg", "#F5F6F8"), ("--danger", "#B91C1C"), ("--ok", "#15803D")]})


def test_pdf(request):
    _require_dev_or_staff(request)
    response = HttpResponse(system_check.render_test_pdf(), content_type="application/pdf")
    response["Content-Disposition"] = 'inline; filename="pdf-test.pdf"'
    return response


# Friendly error pages that never show technical details (spec §21).
@login_not_required
def csrf_failure(request, reason=""):
    """A form whose security code had expired (a page open too long, a second tab, a copy the browser kept).
    Nothing was done. The login page: already logged in → Today; otherwise a fresh login page. Other forms: explain."""
    from django.contrib import messages
    from django.shortcuts import redirect
    from django.urls import reverse
    from django.utils.translation import gettext as _

    if request.path == reverse("accounts:login"):
        if request.user.is_authenticated:
            return redirect("core:home")
        messages.info(request, _("The login page had been open too long. Please log in again."))
        return redirect("accounts:login")
    return render(request, "errors/error.html", {"code": 403, "expired": True}, status=403)


@login_not_required
def error_400(request, exception=None):
    return render(request, "errors/error.html", {"code": 400}, status=400)


@login_not_required
def error_403(request, exception=None):
    from apps.people.access import ADMIN

    return render(request, "errors/error.html", {"code": 403, "ask_admin": str(exception or "") == ADMIN}, status=403)


@login_not_required
def error_404(request, exception=None):
    return render(request, "errors/error.html", {"code": 404}, status=404)


@login_not_required
def error_500(request):
    return render(request, "errors/error.html", {"code": 500}, status=500)


def data_page(request):
    """Settings → Data and exports (administrators): live counts of everything stored, and the full export."""
    from . import exports

    _require_owner(request)
    if request.GET.get("download") == "all":
        from django.http import FileResponse
        from django.utils import timezone

        response = FileResponse(exports.everything_zip(), content_type="application/zip", as_attachment=True,
                                filename=f"dentalcrm-export-{timezone.localdate():%Y-%m-%d}.zip")
        response["Cache-Control"] = "private, no-store"
        return response
    from apps.marketing import lead_excel
    from apps.people.models import LeadSource, Person

    chosen = [p for p in request.GET.get("people", "").split(",") if p.isdigit()]
    return render(request, "core/data.html", {
        "rows": exports.counts(), "nav_active": "settings", "people": ",".join(chosen), "people_count": len(chosen),
        "which": lead_excel.WHICH, "column_groups": lead_excel.column_groups(), "sorts": lead_excel.SORTS,
        "preventiv": lead_excel.PREVENTIV, "exported": lead_excel.EXPORTED,
        "questions": lead_excel.questions_of(lead_excel.leads_for("all")),
        "sources": LeadSource.objects.all(), "groups": lead_excel.group_choices(),
        "nationalities": Person.all_objects.exclude(nationality="").order_by("nationality")
                                            .values_list("nationality", flat=True).distinct()})


def patient_export(request, pk):
    """Everything about one patient in one ZIP (e.g. when they ask for their data)."""
    from django.http import FileResponse
    from django.shortcuts import get_object_or_404
    from django.utils import timezone

    from apps.people.models import Person

    from . import exports

    _require_owner(request)
    person = get_object_or_404(Person.all_objects, pk=pk)
    zipped, _failed = exports.patient_zip(person)
    response = FileResponse(zipped, content_type="application/zip", as_attachment=True,
                            filename=f"{exports._slug(person.display_name)}-{timezone.localdate():%Y-%m-%d}.zip")
    response["Cache-Control"] = "private, no-store"
    return response
