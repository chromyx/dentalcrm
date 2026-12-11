from django import forms
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.http import FileResponse, Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET, require_POST

from apps.people.models import Person
from apps.quotations.forms import errors_text

from apps.core.http import open_stored
from apps.core.models import ClinicSettings

from . import compare, services
from .models import Document
from apps.people.access import check, person_for


def _folder_url(person_pk, folder=""):
    url = f"{reverse('people:detail', args=[person_pk])}?tab=documents"
    return f"{url}&folder={folder}" if folder else url


@require_POST
def upload(request, person_pk):
    """One or many files into one folder. The page sends them one by one so a slow phone connection never times out;
    without JavaScript the whole batch arrives in one request and is handled the same way."""
    person = person_for(request, person_pk)
    folder = request.POST.get("folder", "")
    visit = person.visits.filter(pk=request.POST.get("visit") or None).first() if request.POST.get("visit") else None
    try:
        date = forms.DateField(required=False).clean(request.POST.get("date") or None)
    except ValidationError:
        date = None
    stored, duplicates, errors = 0, 0, []
    for upload in request.FILES.getlist("files"):
        try:
            _doc, created = services.store(person, upload, folder, visit=visit, notes=request.POST.get("notes", ""), date=date)
        except ValidationError as exc:
            errors.append(errors_text(exc))
            continue
        stored += created
        duplicates += not created
    if request.headers.get("x-requested-with") == "fetch":
        return JsonResponse({"stored": stored, "duplicates": duplicates, "errors": errors}, status=200 if not errors else 400)
    if stored:
        messages.success(request, _("%(n)s file(s) saved.") % {"n": stored})
    if duplicates:
        messages.info(request, _("%(n)s file(s) were already in the patient's folders and were not added again.") % {"n": duplicates})
    for error in errors:
        messages.error(request, error)
    if not (stored or duplicates or errors):
        messages.error(request, _("Choose at least one file."))
    return redirect(_folder_url(person.pk, folder))


class DocumentForm(forms.ModelForm):
    class Meta:
        model = Document
        fields = ["folder", "taken_on", "visit", "notes"]
        widgets = {"taken_on": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["visit"].queryset = self.instance.person.visits.all()
        self.fields["visit"].required = False


@require_POST
def add_link(request, person_pk):
    """Save a link to a scan or X-ray kept online (scanners and labs often send a link instead of a file)."""
    person = person_for(request, person_pk)
    folder = request.POST.get("folder") or Document.Folder.XRAY
    field = forms.URLField(max_length=1000, assume_scheme="https")
    try:
        url = field.clean(request.POST.get("url", ""))
        doc, created = services.store_link(person, url, folder, title=request.POST.get("title", ""),
                                           notes=request.POST.get("notes", ""))
    except ValidationError as exc:
        messages.error(request, " ".join(exc.messages))
        return redirect(_folder_url(person.pk, folder))
    messages.success(request, _("Link saved.") if created else _("This link was already saved."))
    return redirect(_folder_url(person.pk, doc.folder))


def detail(request, pk):
    doc = get_object_or_404(Document.all_objects.select_related("person", "visit"), pk=pk)
    check(request, doc.person)
    form = DocumentForm(request.POST or None, instance=doc)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, _("Saved."))
        return redirect(_folder_url(doc.person_id, doc.folder))
    return render(request, "documents/detail.html", {"doc": doc, "person": doc.person, "form": form,
                                                     "nav_active": "patients" if doc.person.is_patient else "leads"})


@require_POST
def archive(request, pk):
    doc = get_object_or_404(Document.all_objects.select_related("person"), pk=pk)
    check(request, doc.person)
    if request.POST.get("restore"):
        doc.restore()
        messages.success(request, _("Restored."))
    else:
        doc.archive()
        messages.success(request, _("File archived. Nothing was deleted; it can be restored."))
    return redirect(_folder_url(doc.person_id, doc.folder))


def _serve(field, content_type, filename=None, download=False):
    response = FileResponse(open_stored(field), content_type=content_type)
    if filename:
        response["Content-Disposition"] = f'{"attachment" if download else "inline"}; filename="{filename}"'
    response["Cache-Control"] = "private, no-store"
    return response


@require_GET
def original(request, pk):
    """The untouched original, exactly as uploaded."""
    doc = get_object_or_404(Document.all_objects.select_related("person"), pk=pk)
    check(request, doc.person)
    safe_name = "".join(c for c in doc.original_filename if c.isalnum() or c in "._- ")[:120] or doc.file.name.rsplit("/", 1)[-1]
    return _serve(doc.file, doc.content_type, safe_name, download=bool(request.GET.get("download")))


@require_GET
def preview(request, pk):
    doc = get_object_or_404(Document.all_objects.select_related("person"), pk=pk)
    check(request, doc.person)
    if not doc.thumbnail:
        raise Http404
    response = _serve(doc.thumbnail, "image/jpeg")
    response["Cache-Control"] = "private, max-age=300"  # previews are small and change never; fine to keep briefly
    return response


def comparison(request, person_pk):
    """Before/after: two photos side by side. Tap a photo below to put it on the left (before) or right (after)."""
    person = person_for(request, person_pk)
    all_photos, before, after = compare.pick(person, request.GET.get("before"), request.GET.get("after"))
    return render(request, "documents/compare.html", {
        "person": person, "photos": all_photos, "before": before, "after": after,
        "nav_active": "patients" if person.is_patient else "leads",
    })


@require_GET
def comparison_image(request, person_pk):
    """The pair as one JPEG to download or share (no patient name on it)."""
    person = person_for(request, person_pk)
    _all, before, after = compare.pick(person, request.GET.get("before"), request.GET.get("after"))
    response = HttpResponse(compare.image(person, before, after, ClinicSettings.get().name), content_type="image/jpeg")
    disposition = "attachment" if request.GET.get("download") else "inline"
    response["Content-Disposition"] = f'{disposition}; filename="before-after.jpg"'
    response["Cache-Control"] = "private, no-store"
    return response


def consent_pdf(request, person_pk, pk):
    """A consent form to print and sign: the clinic's own text (Settings → Preventiv texts, kind Consent form) with the
    patient's name. The signed copy is then uploaded to Documents → Consent forms."""
    from django.template.loader import render_to_string
    from django.utils import timezone, translation
    from weasyprint import HTML

    from apps.catalogue.models import TextBlock
    from apps.quotations.pdf import _logo_data_uri

    person = person_for(request, person_pk)
    block = get_object_or_404(TextBlock, pk=pk, kind=TextBlock.Kind.CONSENT, active=True)
    language = person.preferred_language if person.international else "sq"  # local patients sign in Albanian
    clinic = ClinicSettings.get()
    with translation.override(language):
        html = render_to_string("documents/consent_pdf.html", {
            "person": person, "clinic": clinic, "logo": _logo_data_uri(clinic), "lang": language,
            "title": block.tr("title", language), "body": block.tr("body", language), "today": timezone.localdate()})
    response = HttpResponse(HTML(string=html).write_pdf(), content_type="application/pdf")
    response["Content-Disposition"] = 'inline; filename="consent.pdf"'
    response["Cache-Control"] = "private, no-store"
    return response
