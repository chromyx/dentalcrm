from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import FileResponse, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET, require_POST

from apps.people.models import Person

from . import pdf, services
from . import totals as calc
from .forms import (AcceptForm, AddCustomForm, AddPackageForm, AddServiceForm, AddTextForm, DeclineForm, HeaderForm,
                    LineForm, OptionForm, PaymentForm, PricingForm, TextForm, errors_text)
from .models import Quotation, QuotationLine, QuotationOption, QuotationText, QuotationVersion


def _builder_url(version, anchor=""):
    return reverse("quotations:version", args=[version.pk]) + (f"#{anchor}" if anchor else "")


@require_POST
def create(request, person_pk):
    person = get_object_or_404(Person, pk=person_pk)
    version = services.create_quotation(person)
    messages.success(request, _("Preventiv %(ref)s started.") % {"ref": version.display_ref})
    return redirect(_builder_url(version))


def version_detail(request, pk):
    version = get_object_or_404(QuotationVersion.objects.select_related("quotation__person", "accepted_option"), pk=pk)
    if request.method == "POST":
        try:
            response = _handle(request, version)
        except ValidationError as exc:
            messages.error(request, errors_text(exc))
            response = None
        if response is not None:
            return response
        if not getattr(request, "_form_error", False):
            return redirect(_builder_url(version, request.POST.get("anchor", "")))
    return render(request, "quotations/version.html", _context(request, version))


def _context(request, version):
    result = calc.compute(version)
    editable = not version.is_locked
    failed = getattr(request, "_failed_form", {})
    ctx = {
        "version": version, "quotation": version.quotation, "person": version.quotation.person,
        "result": result, "editable": editable,
        "versions": version.quotation.versions.order_by("-version_no"),
        "is_latest": version.quotation.versions.order_by("-version_no").first().pk == version.pk,
        "texts": version.texts.all(), "options": version.options.all(),
        "problems": services.check_ready(version, result) if editable else [],
        "nav_active": "quotations",
    }
    if editable:
        ctx.update({
            "header_form": failed.get("header") or HeaderForm(instance=version),
            "pricing_form": failed.get("pricing") or PricingForm(instance=version),
            "payment_form": failed.get("payment") or PaymentForm(instance=version),
            "add_service_form": failed.get("add_service") or AddServiceForm(version=version),
            "add_custom_form": failed.get("add_custom") or AddCustomForm(version=version),
            "add_package_form": AddPackageForm(version=version),
            "option_form": OptionForm(), "text_form": TextForm(), "add_text_form": AddTextForm(),
            "line_forms": [(line, failed.get(f"line{line.pk}") or LineForm(instance=line, version=version, prefix=f"l{line.pk}"))
                           for line in version.lines.select_related("option")],
            "suggestions": services.suggested_texts(version, result),
        })
    else:
        ctx.update({"accept_form": AcceptForm(version=version), "decline_form": DeclineForm(), "pdf_name": pdf.filename(version)})
    return ctx


def _invalid(request, key, form):
    request._form_error = True
    request._failed_form = {key: form}
    messages.error(request, _("Please check the highlighted fields."))
    return None


def _handle(request, version):
    """One handler per builder section; each keeps the page where the user was (anchor)."""
    action = request.POST.get("action", "")
    data = request.POST

    if action in {"accept", "decline", "revise", "duplicate"}:
        return _handle_locked(request, version, action)
    services.ensure_draft(version)

    if action == "header":
        form = HeaderForm(data, instance=version)
        if not form.is_valid():
            return _invalid(request, "header", form)
        form.save()
        return None
    if action == "pricing":
        form = PricingForm(data, instance=version)
        if not form.is_valid():
            return _invalid(request, "pricing", form)
        form.save()
        return None
    if action == "payment":
        form = PaymentForm(data, instance=version)
        if not form.is_valid():
            return _invalid(request, "payment", form)
        form.save()
        return None
    if action == "add_service":
        form = AddServiceForm(data, version=version)
        if not form.is_valid():
            return _invalid(request, "add_service", form)
        c = form.cleaned_data
        services.add_service_line(version, c["service"], c["quantity"], option=c["option"], visit_no=c["visit_no"], teeth=c["teeth_text"])
        return None
    if action == "add_custom":
        form = AddCustomForm(data, version=version)
        if not form.is_valid():
            return _invalid(request, "add_custom", form)
        c = form.cleaned_data
        services.add_custom_line(version, c["name"], c["unit_price"], c["quantity"], visit_no=c["visit_no"],
                                 option=c["option"], save_to_list=c["save_to_list"])
        return None
    if action == "add_package":
        form = AddPackageForm(data, version=version)
        if form.is_valid():
            services.add_package(version, form.cleaned_data["package"], option=form.cleaned_data["option"])
        return None
    if action == "line":
        line = get_object_or_404(QuotationLine, pk=data.get("line"), version=version)
        if data.get("remove"):
            services.remove_line(line)
            return None
        form = LineForm(data, instance=line, version=version, prefix=f"l{line.pk}")
        if not form.is_valid():
            return _invalid(request, f"line{line.pk}", form)
        c = form.cleaned_data
        teeth_changed = c["teeth_text"] != line.teeth
        quantity = len(c["teeth_text"]) if teeth_changed and c["teeth_text"] else c["quantity"]
        services.update_line(line, name=c["name"], description=c["description"], teeth=c["teeth_text"], quantity=quantity,
                             unit_price=c["unit_price"], standard_price=c["standard_price"], is_included=c["is_included"],
                             visit_no=c["visit_no"], option=c["option"])
        return None
    if action == "option_add":
        form = OptionForm(data)
        if form.is_valid():
            services.add_option(version, form.cleaned_data["label"])
        return None
    if action == "option":
        option = get_object_or_404(QuotationOption, pk=data.get("option"), version=version)
        if data.get("remove"):
            for line in option.lines.all():  # its treatments go back to "all options" (saved one by one: audited)
                line.option = None
                line.save()
            option.delete()
        elif data.get("label", "").strip():
            option.label = data["label"].strip()[:120]
            option.save()
        return None
    if action == "text_add":
        if data.get("block"):
            form = AddTextForm(data)
            if form.is_valid():
                services.add_text(version, block=form.cleaned_data["block"])
        else:
            form = TextForm(data)
            if form.is_valid():
                services.add_text(version, title=form.cleaned_data["title"], body=form.cleaned_data["body"])
        return None
    if action == "text":
        text = get_object_or_404(QuotationText, pk=data.get("text"), version=version)
        if data.get("remove"):
            text.delete()
        else:
            form = TextForm(data)
            if form.is_valid():
                text.title, text.body = form.cleaned_data["title"], form.cleaned_data["body"]
                text.save()
        return None
    if action == "send":
        services.mark_sent(version)
        messages.success(request, _("Preventiv marked as sent and locked. A follow-up was planned."))
        return redirect(_builder_url(version))
    if action == "discard":
        quotation = services.discard_draft(version)
        messages.success(request, _("Draft discarded."))
        return redirect(f"{reverse('people:detail', args=[quotation.person_id])}?tab=preventivs")
    return None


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
        return redirect(_builder_url(version))
    if action == "decline":
        form = DeclineForm(request.POST)
        if form.is_valid():
            services.decline(version, form.cleaned_data["note"])
            messages.success(request, _("Marked as declined."))
        return redirect(_builder_url(version))
    return None


def quotation_list(request):
    services.expire_overdue()
    qs = Quotation.objects.select_related("person").prefetch_related("versions")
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
    params = request.GET.copy()
    params.pop("page", None)
    return render(request, "quotations/list.html", {
        "page": page, "query_string": params.urlencode(), "q": q, "status": status,
        "statuses": QuotationVersion.Status.choices, "nav_active": "quotations",
    })


@require_GET
def version_pdf(request, pk):
    """Sent versions: the stored PDF, exactly as it was created. Drafts: a preview marked DRAFT, never stored."""
    version = get_object_or_404(QuotationVersion.objects.select_related("quotation__person"), pk=pk)
    disposition = "attachment" if request.GET.get("download") else "inline"
    if version.is_locked:
        stored = pdf.store_pdf(version)  # versions sent before PDFs existed get theirs once, from their locked content
        response = FileResponse(stored.open("rb"), content_type="application/pdf")
        response["Content-Disposition"] = f'{disposition}; filename="{pdf.filename(version)}"'
    else:
        response = HttpResponse(pdf.render_pdf(version, draft=True), content_type="application/pdf")
        response["Content-Disposition"] = f'{disposition}; filename="DRAFT-{pdf.filename(version)}"'
    response["Cache-Control"] = "private, no-store"
    return response
