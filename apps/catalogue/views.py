from django.contrib import messages
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from apps.backups.views import staff_member_required

from .forms import CategoryForm, PackageForm, PackageLineFormSet, ServiceForm, ServiceRowForm, TextBlockForm
from .models import Package, Service, ServiceCategory, TextBlock


def service_list(request):
    """Price list: every service is one editable row; a blank row at the top adds a new one. Staff change prices too
    (owner, 2026-12-11); every change is in the history."""
    show = request.GET.get("show", "active")
    services = Service.objects.select_related("category")
    if show == "active":
        services = services.filter(active=True)
    rows = [(s, ServiceRowForm(instance=s, prefix=f"s{s.pk}")) for s in services]
    new_form = ServiceRowForm(prefix="new")
    category_form = CategoryForm(prefix="cat")

    if request.method == "POST":
        action = request.POST.get("action")
        if action == "add":
            new_form = ServiceRowForm(request.POST, prefix="new")
            if new_form.is_valid():
                service = new_form.save()
                messages.success(request, _("Added %(name)s.") % {"name": service})
                return redirect("catalogue:services")
        elif action == "save" and (pk := request.POST.get("pk", "")).isdigit():
            service = get_object_or_404(Service, pk=int(pk))
            form = ServiceRowForm(request.POST, instance=service, prefix=f"s{service.pk}")
            if form.is_valid():
                form.save()
                messages.success(request, _("Saved %(name)s.") % {"name": service})
                return redirect(f"{request.path}?show={show}#service-{service.pk}")
            rows = [(s, form if s.pk == service.pk else f) for s, f in rows]
        elif action == "category":
            category_form = CategoryForm(request.POST, prefix="cat")
            if category_form.is_valid():
                category_form.save()
                messages.success(request, _("Category added."))
                return redirect("catalogue:services")

    return render(request, "catalogue/service_list.html", {
        "rows": rows, "new_form": new_form, "category_form": category_form, "show": show,
        "categories": ServiceCategory.objects.all(),
    })


@staff_member_required
@require_POST
def starter_kit(request):
    """A new clinic's starting price list: common treatments without prices, and a consent template (KT2)."""
    from .starter import add_starter_kit

    added = add_starter_kit()
    messages.success(request, _("%(count)s common treatments added, without prices: type each price and press Save.")
                     % {"count": added})
    return redirect("catalogue:services")


def service_edit(request, pk):
    service = get_object_or_404(Service, pk=pk)
    form = ServiceForm(request.POST or None, instance=service)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, _("Saved %(name)s.") % {"name": service})
        return redirect("catalogue:services")
    return render(request, "catalogue/service_form.html", {"form": form, "service": service})


@staff_member_required
@require_POST
def service_archive(request, pk):
    service = get_object_or_404(Service, pk=pk)
    service.archive()
    messages.success(request, _("%(name)s removed from the price list. Old preventivi keep their copy.") % {"name": service})
    return redirect("catalogue:services")


@staff_member_required
def package_list(request):
    packages = Package.objects.prefetch_related("lines__service")
    return render(request, "catalogue/package_list.html", {"packages": packages})


@staff_member_required
def package_edit(request, pk=None):
    package = get_object_or_404(Package, pk=pk) if pk else Package()
    form = PackageForm(request.POST or None, instance=package)
    formset = PackageLineFormSet(request.POST or None, instance=package, prefix="lines")
    if request.method == "POST" and form.is_valid() and formset.is_valid():
        with transaction.atomic():
            package = form.save()
            formset.instance = package
            lines = formset.save(commit=False)
            for obj in formset.deleted_objects:
                obj.delete()
            for order, line in enumerate(lines):
                line.order = order
                line.save()
        messages.success(request, _("Package saved."))
        return redirect("catalogue:packages")
    return render(request, "catalogue/package_form.html", {"form": form, "formset": formset, "package": package})


@staff_member_required
@require_POST
def package_archive(request, pk):
    get_object_or_404(Package, pk=pk).archive()
    messages.success(request, _("Package removed."))
    return redirect("catalogue:packages")


@staff_member_required
def text_list(request):
    return render(request, "catalogue/text_list.html", {"blocks": TextBlock.objects.all()})


@staff_member_required
def text_edit(request, pk=None):
    block = get_object_or_404(TextBlock, pk=pk) if pk else TextBlock()
    form = TextBlockForm(request.POST or None, instance=block)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, _("Text saved."))
        return redirect("catalogue:texts")
    return render(request, "catalogue/text_form.html", {"form": form, "block": block})


@staff_member_required
@require_POST
def text_archive(request, pk):
    get_object_or_404(TextBlock, pk=pk).archive()
    messages.success(request, _("Text removed."))
    return redirect("catalogue:texts")
