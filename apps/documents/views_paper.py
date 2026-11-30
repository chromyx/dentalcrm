"""Owner-only pages for Old paper files: upload, batch out, results in, review and approve (docs/PLAN_PAPER_FILES.md)."""

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db.models import Count, Q
from django.http import FileResponse, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET, require_http_methods, require_POST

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
    qs = (PaperFile.objects.select_related("person")
          .annotate(n_photos=Count("photos", filter=Q(photos__archived_at__isnull=True))))
    if status:
        qs = qs.filter(status=status)
    files = list(qs[:200])
    firsts = {}
    for photo in PaperFilePhoto.objects.filter(paper_file__in=files).order_by("-order", "-id"):
        firsts[photo.paper_file_id] = photo  # the last one written wins: the first photo of each file
    for pf in files:
        pf.first_photo = firsts.get(pf.pk)
    return render(request, "documents/paper_files.html", {
        "files": files,
        "counts": paper_files.paper_file_counts(),
        "status_filter": status,
        "extra_kinds": paper_files.extra_kinds_summary(),
        "to_review": paper_files.next_to_review(),
        "nav_active": "settings",
    })


@owner_required
@require_POST
def paper_files_upload(request):
    """Photos of one patient's file, or loose photos. The page's script sends loose photos a few at a time into one
    loose file (`into`) and gets JSON back, so hundreds of photos never travel in one request (Django takes at most
    100 files per request, and the live server's proxy has time limits)."""
    wants_json = request.headers.get("Accept", "").startswith("application/json")
    uploads = request.FILES.getlist("files")
    loose = request.POST.get("mode") == "loose"
    into = request.POST.get("into", "")
    target = None
    if loose and into:
        target = paper_files.open_loose_file(int(into)) if into.isdigit() else None
        if target is None:
            return JsonResponse({"error": _("That loose-photos upload is no longer open.")}, status=400)
    if not uploads:
        if wants_json:
            return JsonResponse({"error": _("Choose at least one photo.")}, status=400)
        messages.error(request, _("Choose at least one photo."))
        return redirect(reverse("documents:paper_files"))
    pf, errors = paper_files.store_paper_file_uploads(uploads, loose=loose, into=target)
    if wants_json:
        return JsonResponse({"id": pf.pk if pf else None, "stored": len(uploads) - len(errors), "errors": errors})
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


@owner_required
@require_POST
def paper_files_results(request):
    upload = request.FILES.get("results")
    if upload is None:
        messages.error(request, _("Choose the results.json file."))
        return redirect(reverse("documents:paper_files"))
    try:
        data = paper_files.load_results(upload)
    except ValidationError as exc:
        messages.error(request, " ".join(exc.messages))
        return redirect(reverse("documents:paper_files"))
    marked, errors = paper_files.apply_read_results(data)
    if errors:
        messages.error(request, _("Nothing was saved. Fix these in results.json and upload it again:"))
        for err in errors[:50]:
            messages.error(request, err)
        if len(errors) > 50:
            messages.error(request, _("…and %(n)s more.") % {"n": len(errors) - 50})
    else:
        messages.success(request, _("%(n)s paper file(s) read and ready for review.") % {"n": marked})
    return redirect(reverse("documents:paper_files"))


def _photo_choices(request, pf):
    return {photo.pk: request.POST.get(f"photo_{photo.pk}", "") for photo in pf.photos.all()}


@owner_required
@require_http_methods(["GET", "POST"])
def paper_file_review(request, pk):
    pf = get_object_or_404(PaperFile, pk=pk)
    values = paper_files.review_values(pf)
    problems = []
    if request.method == "POST":
        action = request.POST.get("action")
        values = {key: request.POST.get(key, "").strip() for key in paper_files.READ_FIELDS}
        if pf.status != PaperFile.Status.APPROVED:
            taken_out = paper_files.update_photos(pf, _photo_choices(request, pf))
            if taken_out:
                messages.info(request, _("%(n)s photo(s) taken out of this file; they wait to be read again.")
                              % {"n": taken_out})
        try:
            if action == "approve":
                person, created = paper_files.approve(pf, values)
                messages.success(request, (_("Approved: new patient %(name)s.") if created else
                                           _("Approved: added to %(name)s, already in the CRM.")) % {"name": person})
                return _after_review(pf)
            if action == "skip":
                paper_files.set_status(pf, PaperFile.Status.SKIPPED)
                messages.success(request, _("Paper file #%(id)s skipped.") % {"id": pf.pk})
                return _after_review(pf)
            if action == "waiting":
                paper_files.set_status(pf, PaperFile.Status.WAITING)
                messages.success(request, _("Paper file #%(id)s is waiting again; it comes in the next batch.")
                                 % {"id": pf.pk})
                return redirect(reverse("documents:paper_file_review", args=[pf.pk]))
        except ValidationError as exc:
            problems = exc.messages
        pf.refresh_from_db()
    row, field_problems = paper_files.check_values(values)
    previous, following = paper_files.neighbours(pf)
    return render(request, "documents/paper_file_review.html", {
        "pf": pf,
        "photos": list(pf.photos.all()),
        "values": values,
        "problems": problems,
        "field_problems": [] if problems else (field_problems if pf.status != PaperFile.Status.APPROVED else []),
        "existing": None if pf.status == PaperFile.Status.APPROVED else paper_files.already_in_crm(row),
        "extra_kinds": (pf.fields_read or {}).get("extra_kinds") or [],
        "previous": previous,
        "following": following,
        "kinds": PaperFilePhoto.Kind.choices,
        "nav_active": "settings",
    })


def _after_review(pf):
    following = paper_files.next_to_review(after=pf)
    if following is not None:
        return redirect(reverse("documents:paper_file_review", args=[following.pk]))
    return redirect(reverse("documents:paper_files"))
