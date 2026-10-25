from django.conf import settings
from django.contrib.auth.decorators import login_not_required
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import redirect, render

from .services import system_check


def _require_dev_or_staff(request):
    # Login is already required by middleware. On the live server, only administrators see system details.
    if not (settings.DEBUG or request.user.is_staff):
        raise Http404


def home(request):
    return redirect("core:system_check")


@login_not_required
def health(request):
    """Minimal public check for the hosting provider. Reveals nothing beyond up/down."""
    ok = system_check.check_database().ok
    return JsonResponse({"status": "ok" if ok else "error"}, status=200 if ok else 503)


def system_check_page(request):
    _require_dev_or_staff(request)
    results = system_check.run_all()
    return render(
        request,
        "core/system_check.html",
        {"results": results, "all_ok": all(r.ok for r in results)},
    )


def test_pdf(request):
    _require_dev_or_staff(request)
    response = HttpResponse(system_check.render_test_pdf(), content_type="application/pdf")
    response["Content-Disposition"] = 'inline; filename="pdf-test.pdf"'
    return response
