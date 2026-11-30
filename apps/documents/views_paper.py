"""Owner-only views for Old paper files (upload, batch export, results import, review & approve)."""

from django.contrib import messages
from django.http import FileResponse, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET, require_POST

from apps.backups.views import owner_required
from apps.core.http import open_stored

from . import paper_files
from .models import PaperFile, PaperFilePhoto


@owner_required
@require_GET
def paper_files_page(request):
    status = request.GET.get("status", "")
    if status not in PaperFile.Status.values:
        status = ""
    qs = PaperFile.objects.select_related("person").prefetch_related("photos")
    if status:
        qs = qs.filter(status=status)
    return render(
        request,
        "documents/paper_files.html",
        {
            "files": qs[:200],
            "counts": paper_files.paper_file_counts(),
            "status_filter": status,
            "extra_kinds": paper_files.extra_kinds_summary(),
            "nav_active": "settings",
        },
    )


@owner_required
@require_POST
def paper_files_upload(request):
    loose = request.POST.get("mode") == "loose"
    uploads = request.FILES.getlist("files")
    if not uploads:
        messages.error(request, _("Choose at least one photo."))
        return redirect(reverse("documents:paper_files"))
    pf, errors = paper_files.store_paper_file_uploads(uploads, loose=loose)
    if pf is not None:
        count = pf.photos.count()
        if loose:
            messages.success(request, _("%(n)s loose photo(s) uploaded and waiting to be grouped.") % {"n": count})
        else:
            messages.success(request, _("Patient file #%(id)s created with %(n)s photo(s).") % {"id": pf.pk, "n": count})
    for err in errors:
        messages.error(request, err)
    return redirect(reverse("documents:paper_files"))


@owner_required
@require_GET
def paper_file_photo(request, pk):
    photo = get_object_or_404(PaperFilePhoto.all_objects, pk=pk)
    return FileResponse(open_stored(photo.file), content_type="image/jpeg")


@owner_required
@require_GET
def paper_files_batch(request):
    size = 50 if request.GET.get("size") == "50" else 20
    data, _count = paper_files.build_waiting_batch_zip(limit=size)
    if data is None:
        messages.info(request, _("No waiting files to download."))
        return redirect(reverse("documents:paper_files"))
    response = HttpResponse(data, content_type="application/zip")
    response["Content-Disposition"] = 'attachment; filename="paper_files_batch.zip"'
    return response
