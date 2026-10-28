from functools import wraps

from django.contrib import messages
from django.http import Http404
from django.shortcuts import redirect, render
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from . import service, tasks
from .models import BackupRun, RestoreTest


def staff_member_required(view):
    """Administrators only. Login itself is handled by the normal login page (middleware); others get "not found"."""
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_staff:
            raise Http404
        return view(request, *args, **kwargs)
    return wrapper


def owner_required(view):
    """The Owner only (backups, users, Meta, Google, history of changes, every download). Others get "not found"."""
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_superuser:
            raise Http404
        return view(request, *args, **kwargs)
    return wrapper


@owner_required
def backups_page(request):
    return render(request, "backups/backups.html", {
        "status": service.status(),
        "runs": BackupRun.objects.all()[:40],
        "tests": RestoreTest.objects.all()[:10],
        "nav_active": "settings",
    })


@owner_required
@require_POST
def backup_now(request):
    tasks.backup_manual.delay()
    messages.success(request, _("Backup started. It runs in the background; refresh this page in a minute."))
    return redirect("backups:page")


@owner_required
@require_POST
def restore_test_now(request):
    tasks.restore_test.delay()
    messages.success(request, _("Restore test started. It runs in the background; refresh this page in a minute."))
    return redirect("backups:page")
