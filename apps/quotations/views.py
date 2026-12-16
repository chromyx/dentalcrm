from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import FileResponse, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET, require_POST

from apps.catalogue.models import Service, TextBlock
from apps.core import live
from apps.core.http import next_url, open_stored
from apps.people.models import FollowUp, Person

from . import pdf, services
from . import totals as calc
from .forms import (AcceptForm, BuilderForm, DeclineForm, ExtraFormSet, LineFormSet, TextFormSet, errors_text,
                    extra_initial, line_initial, text_initial)
from .models import Quotation, QuotationVersion
from apps.people.access import check, person_for, visible_people


def _builder_url(version, anchor=""):
    return reverse("quotations:version", args=[version.pk]) + (f"#{anchor}" if anchor else "")


@require_POST
def create(request, person_pk):
    person = person_for(request, person_pk)
    version = services.create_quotation(person)
    messages.success(request, _("Preventiv %(ref)s started.") % {"ref": version.display_ref})
    return redirect(_builder_url(version))


def _services_for(version):
    """Active treatments, plus any inactive ones already used on this preventiv."""
    used = version.lines.exclude(service=None).values_list("service_id", flat=True)
    return Service.objects.filter(Q(active=True) | Q(pk__in=used)).select_related("category")


def _price_data(version, services_qs):
    """Name and prices per treatment, in this preventiv's language and currency, so a row fills in when one is picked."""
    data = {}
    for s in services_qs:
        try:
            price, standard = services.list_price(s, version), services.list_standard(s, version)
        except ValidationError:
            price = standard = None  # lek preventiv without an exchange rate: the user types the price
        data[str(s.pk)] = {"name": s.tr("name", version.language), "price": None if price is None else str(price),
                           "standard": None if standard is None else str(standard), "included": s.included}
    return data


@require_POST
def archive(request, pk):
    """Delete: the preventiv and all its versions leave every list; it can be restored for 6 hours, then it is removed."""
    quotation = get_object_or_404(Quotation.all_objects.select_related("person"), pk=pk)
    check(request, quotation.person)
    if request.POST.get("restore"):
        quotation.restore()
        messages.success(request, _("Preventiv %(ref)s restored.") % {"ref": quotation.reference})
        return redirect(_builder_url(quotation.versions.order_by("-version_no").first()))
    quotation.archive()
    messages.success(request, _("Preventiv %(ref)s deleted. It can be restored from the patient's Preventivi tab for 6 hours.") % {"ref": quotation.reference})
    return redirect(f"{reverse('people:detail', args=[quotation.person_id])}?tab=preventivs")


def version_detail(request, pk):
    version = get_object_or_404(QuotationVersion.objects.select_related("quotation__person", "accepted_option"), pk=pk)
    check(request, version.quotation.person)
    forms = None
    if request.method == "POST":
        try:
            response, forms = _handle(request, version)
        except ValidationError as exc:
            messages.error(request, errors_text(exc))
            response = redirect(_builder_url(version))
        if response is not None:
            return response
    return render(request, "quotations/version.html", _context(version, forms))


def _context(version, forms=None):
    result = calc.compute(version)
    editable = not version.is_locked
    ctx = {
        "version": version, "quotation": version.quotation, "person": version.quotation.person,
        "result": result, "editable": editable,
        "versions": version.quotation.versions.order_by("-version_no"),
        "is_latest": version.quotation.versions.order_by("-version_no").first().pk == version.pk,
        "texts": version.texts.all(), "options": version.options.all(),
        "nav_active": "quotations", "seen_version": _seen(version),
    }
    if editable:
        services_qs = _services_for(version)
        builder, lines, texts, extras = forms or (
            BuilderForm(instance=version),
            LineFormSet(prefix="lines", initial=line_initial(version), form_kwargs={"services_qs": services_qs}),
            TextFormSet(prefix="texts", initial=text_initial(version)),
            ExtraFormSet(prefix="extras", initial=extra_initial(version)),
        )
        ctx.update({
            "form": builder, "lines": lines, "text_forms": texts, "extra_forms": extras,
            "price_data": _price_data(version, services_qs),
            "problems": services.check_ready(version, result),
            "suggestions": services.suggested_texts(version, result),
            "unsaved": forms is not None,  # a save that failed: what is on the page is not saved
        })
    else:
        ctx.update({"accept_form": AcceptForm(version=version), "decline_form": DeclineForm(), "pdf_name": pdf.filename(version),
                    "planned_visits": list(version.visits.all())})
    return ctx


def _save(request, version, pdf_language=None):
    """Validate the whole page; save everything at once or nothing. Returns the bound forms when invalid."""
    services_qs = _services_for(version)
    data = request.POST.copy() if pdf_language else request.POST
    if pdf_language:
        data["language"] = pdf_language
    builder = BuilderForm(data, instance=version)
    lines = LineFormSet(request.POST, prefix="lines", initial=line_initial(version), form_kwargs={"services_qs": services_qs})
    texts = TextFormSet(request.POST, prefix="texts", initial=text_initial(version))
    # A page opened before extra costs existed has no extras section: leave the extras as they are.
    has_extras = "extras-TOTAL_FORMS" in request.POST
    extras = ExtraFormSet(request.POST if has_extras else None, prefix="extras", initial=extra_initial(version))
    if live.changed_since(request, _seen(version)):  # someone saved this preventiv after the page was opened
        messages.error(request, live.conflict_message(version))
        builder.is_valid(), lines.is_valid(), texts.is_valid()  # so the page shows what was typed
        return (builder, lines, texts, extras)
    if not (builder.is_valid() and lines.is_valid() and texts.is_valid() and (extras.is_valid() or not has_extras)):
        messages.error(request, _("Please check the highlighted fields. Nothing was saved."))
        return (builder, lines, texts, extras)
    rows = []
    for form in lines.forms:
        c = form.cleaned_data
        if not c or (not form.has_changed() and not c.get("id")):
            continue
        rows.append({**c, "delete": c.get("DELETE", False)})
    text_rows = [{**f.cleaned_data, "delete": f.cleaned_data.get("DELETE", False)}
                 for f in texts.forms if f.cleaned_data and (f.has_changed() or f.cleaned_data.get("id"))]
    extra_rows = None if not has_extras else [
        {**f.cleaned_data, "delete": f.cleaned_data.get("DELETE", False)}
        for f in extras.forms if f.cleaned_data and (f.has_changed() or f.cleaned_data.get("id"))]
    services.save_builder(version, builder.header(), builder.option_names(), rows, text_rows,
                          package=builder.cleaned_data.get("package"), extras=extra_rows)
    return None


def _seen(version):
    return live.fingerprint(QuotationVersion.objects.filter(pk=version.pk).values_list("updated_at", flat=True).first())


def _handle(request, version):
    action = request.POST.get("action", "")
    if action in {"accept", "decline", "revise", "duplicate"}:
        return _handle_locked(request, version, action), None
    services.ensure_draft(version)

    if request.POST.get("add_block"):  # "Add it" on a suggestion also saves what was typed
        action = "save"
    pdf_language = action.removeprefix("save_preview_") if action.startswith("save_preview_") else None
    if pdf_language in QuotationVersion.Language.values:
        action = "save_preview"
    else:
        pdf_language = None
    if action in {"save", "save_preview", "save_send"}:
        failed = _save(request, version, pdf_language)
        if failed:
            return None, failed
        version.refresh_from_db()
        if request.POST.get("add_block", "").isdigit():
            block = TextBlock.objects.filter(pk=int(request.POST["add_block"])).first()
            if block:
                services.add_text(version, block=block)
        if action == "save_preview":
            return redirect(reverse("quotations:pdf", args=[version.pk])), None
        if action == "save_send":
            services.mark_sent(version)
            planned = (version.reception_tasks.exists()
                       or FollowUp.objects.filter(rule_key=f"quote-sent:{version.pk}").exists())
            messages.success(request, _("Preventiv marked as sent and locked. A follow-up was planned.") if planned
                             else _("Preventiv marked as sent and locked. No follow-up was planned."))
        else:
            messages.success(request, _("Saved."))
        return redirect(_builder_url(version)), None
    if action == "discard":
        quotation = services.discard_draft(version)
        messages.success(request, _("Deleted."))
        if version.version_no > 1:  # back to the newest remaining version
            return redirect(_builder_url(quotation.versions.order_by("-version_no").first())), None
        return redirect(f"{reverse('people:detail', args=[quotation.person_id])}?tab=preventivs"), None
    return redirect(_builder_url(version)), None


def _back(request, version):
    """After a quick answer from another page (Today, the patient file), go back there."""
    return redirect(next_url(request, _builder_url(version)))


def _handle_locked(request, version, action):
    if action == "revise":
        new = services.revise(version)
        messages.success(request, _("Version %(n)s created. The earlier version is kept unchanged.") % {"n": new.version_no})
        return redirect(_builder_url(new))
    if action == "duplicate":
        new = services.duplicate(version)
        messages.success(request, _("Copied as a new preventiv %(ref)s.") % {"ref": new.display_ref})
        return redirect(_builder_url(new))
    if action == "accept":
        form = AcceptForm(request.POST, version=version)
        if form.is_valid():
            services.accept(version, form.cleaned_data["accepted_on"], form.cleaned_data.get("option"), form.cleaned_data["note"])
            messages.success(request, _("Marked as accepted."))
        else:
            messages.error(request, _("Choose which option the patient accepted."))
        return _back(request, version)
    if action == "decline":
        form = DeclineForm(request.POST)
        if form.is_valid():
            services.decline(version, form.cleaned_data["note"])
            messages.success(request, _("Marked as declined."))
        return _back(request, version)
    return redirect(_builder_url(version))


def quotation_list(request):
    services.expire_overdue()
    qs = visible_people(request, Quotation.objects.select_related("person").prefetch_related("versions"), "person__")
    q = request.GET.get("q", "").strip()
    status = request.GET.get("status", "")
    if q:
        qs = qs.filter(Q(reference__icontains=q) | Q(person__first_name__icontains=q) | Q(person__last_name__icontains=q)
                       | Q(person__social_handle__icontains=q))
    rows = []
    for quotation in qs:
        current = max(quotation.versions.all(), key=lambda v: v.version_no, default=None)
        if current and (not status or current.status == status):
            rows.append((quotation, current))
    page = Paginator(rows, 25).get_page(request.GET.get("page"))
    for _quotation, v in page:  # drafts have no stored totals yet: work them out for the list
        v.list_totals = (v.totals or {}).get("options") if v.is_locked else [
            {"label": r["label"], "total": r["total"]} for r in calc.compute(v)["options"]]
    params = request.GET.copy()
    params.pop("page", None)
    return render(request, "quotations/list.html", {
        "page": page, "query_string": params.urlencode(), "q": q, "status": status,
        "statuses": QuotationVersion.Status.choices, "nav_active": "quotations",
    })


@require_GET
def version_pdf(request, pk, name=None):
    """Sent versions: the stored PDF, exactly as it was created. Drafts: a preview marked DRAFT, never stored."""
    version = get_object_or_404(QuotationVersion.objects.select_related("quotation__person"), pk=pk)
    check(request, version.quotation.person)
    disposition = "attachment" if request.GET.get("download") else "inline"
    if version.is_locked:
        stored = pdf.store_pdf(version)  # versions sent before PDFs existed get theirs once, from their locked content
        response = FileResponse(open_stored(stored), content_type="application/pdf")
        response["Content-Disposition"] = f'{disposition}; filename="{pdf.filename(version)}"'
    else:
        response = HttpResponse(pdf.render_pdf(version, draft=True), content_type="application/pdf")
        response["Content-Disposition"] = f'{disposition}; filename="DRAFT-{pdf.filename(version)}"'
    response["Cache-Control"] = "private, no-store"
    return response
