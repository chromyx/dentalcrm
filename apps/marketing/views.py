from datetime import date

from django import forms
from django.contrib import messages
from django.db.models import Count
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy
from django.views.decorators.http import require_POST

from apps.backups.views import owner_required
from apps.finance.services import PERIODS, period_range
from apps.people.models import Lead
from apps.quotations.forms import MONEY

from . import meta, services
from .models import AdSpend, CampaignGroup, MetaConnection, MetaForm, SyncRun
from apps.people.access import admin_only


class ConnectForm(forms.Form):
    token = forms.CharField(label=gettext_lazy("Meta access key (system user token)"), widget=forms.PasswordInput(render_value=False),
                            help_text=gettext_lazy("Paste it from Meta Business Settings → System users. It is stored encrypted and never shown again."))
    ad_account_id = forms.CharField(label=gettext_lazy("Ad account ID"), required=False,
                                    help_text=gettext_lazy("For ad spend, e.g. act_1234567890 (Ads Manager → account menu)."))


@owner_required
def meta_page(request):
    conn = MetaConnection.get()
    form = ConnectForm(request.POST or None)
    if request.method == "POST":
        action = request.POST.get("action")
        if action == "connect" and form.is_valid():
            try:
                pages = services.connect(form.cleaned_data["token"], form.cleaned_data["ad_account_id"])
            except meta.MetaError as exc:
                messages.error(request, _("Meta did not accept the key: %(error)s") % {"error": exc})
            else:
                request.session["meta_pages"] = [{"id": p["id"], "name": p.get("name", "")} for p in pages]
                services.refresh_forms()
                messages.success(request, _("Connected to Meta."))
                return redirect("marketing:meta")
        elif action == "page":
            services.choose_page(request.POST.get("page_id", ""), request.session.get("meta_pages", []))
            services.refresh_forms()
            return redirect("marketing:meta")
        elif action == "forms":
            enabled, older = set(request.POST.getlist("enabled")), set(request.POST.getlist("older"))
            for f in MetaForm.objects.all():
                if f.import_enabled != (f.form_id in enabled) or f.is_older != (f.form_id in older):
                    f.import_enabled, f.is_older = f.form_id in enabled, f.form_id in older
                    f.save()
            services.apply_older_forms()
            conn.active = bool(request.POST.get("active"))
            if request.POST.get("import_days", "").isdigit():
                conn.import_days = min(max(int(request.POST["import_days"]), 1), 90)
            conn.save()
            messages.success(request, _("Saved."))
            return redirect("marketing:meta")
        elif action == "groups":  # campaign groups: each row a name and its words; an empty name removes the row
            from datetime import date as _date
            from decimal import Decimal, InvalidOperation

            from apps.core.money import plain_amount

            def number(value):
                try:
                    return Decimal(plain_amount(value)).quantize(Decimal("0.01")) if value.strip() else None
                except InvalidOperation:
                    return None

            def day(value):
                try:
                    return _date.fromisoformat(value) if value else None
                except ValueError:
                    return None

            rows = zip(request.POST.getlist("group_name"), request.POST.getlist("group_words"), request.POST.getlist("group_cpl"),
                       request.POST.getlist("group_before"), request.POST.getlist("group_from"))
            CampaignGroup.objects.all().delete()
            for order, (name, word, cpl, before, start) in enumerate(rows, start=1):
                if name.strip() and word.strip():
                    CampaignGroup.objects.create(name=name.strip()[:80], words=word.strip()[:200], order=order,
                                                 cost_per_lead=number(cpl), spent_before=number(before), counted_from=day(start))
            messages.success(request, _("Campaign groups saved."))
            return redirect(f"{reverse('marketing:meta')}#groups")
        elif action == "sync":
            runs = [services.refresh_forms(), services.sync_leads(), services.sync_spend(days=30)]
            failed = [r for r in runs if r and not r.ok]
            if failed:
                messages.error(request, failed[0].error)
            else:
                messages.success(request, _("Synced with Meta."))
            return redirect("marketing:meta")
        elif action == "csv":
            files = [f for f in request.FILES.getlist("files") if f.name.lower().endswith(".csv") and f.size < 10 * 1024 * 1024]
            if not files:
                messages.error(request, _("Choose one or more CSV files downloaded from Meta."))
            else:
                done = services.import_csv(files)
                messages.success(request, _(
                    "%(added)s leads added (%(old)s Old, %(older)s Older), %(already)s were already in the CRM, "
                    "%(tests)s Meta test leads skipped.") % done)
            return redirect(f"{reverse('marketing:meta')}#csv")
        elif action == "everything":
            from .tasks import import_everything

            import_everything.delay()
            messages.success(request, _("Importing every lead Meta still has, from every page and form. "
                                        "It runs in the background: refresh this page in a minute or two."))
            return redirect("marketing:meta")
        elif action == "disconnect":
            services.disconnect()
            messages.success(request, _("Disconnected. Imported leads and spend stay in the CRM."))
            return redirect("marketing:meta")
    forms = list(MetaForm.objects.order_by("page_name", "name"))
    in_crm = dict(Lead.all_objects.filter(external_id__startswith="meta:").values_list("form_id").annotate(n=Count("pk")))
    for f in forms:
        f.in_crm = in_crm.get(f.form_id, 0)
    counts = {"meta": sum(f.meta_leads or 0 for f in forms), "expired": sum(f.meta_expired or 0 for f in forms),
              "crm": sum(f.in_crm for f in forms)}
    return render(request, "marketing/meta.html", {
        "conn": conn, "form": form, "forms": forms, "counts": counts, "runs": SyncRun.objects.all()[:15],
        "problems": services.problems(),
        "pages": request.session.get("meta_pages", []), "nav_active": "settings", "groups": CampaignGroup.objects.all(),
    })


class SpendForm(forms.ModelForm):
    class Meta:
        model = AdSpend
        fields = ["date", "campaign_name", "spend", "currency", "note"]
        widgets = {"date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"), "spend": forms.NumberInput(attrs=MONEY)}
        help_texts = {"campaign_name": gettext_lazy("Use the same name as the leads' campaign, e.g. “Google – implants”.")}


def _date(text):
    try:
        return date.fromisoformat(text)
    except (TypeError, ValueError):
        return None


@admin_only
def campaigns(request):
    """Advertising for the period: spend, leads, patients, cost per lead and per patient, money received."""
    period = request.GET.get("period", "month")
    start, end = _date(request.GET.get("from")), _date(request.GET.get("to"))
    if start and end:
        period = "custom"
    elif period not in dict(PERIODS):
        period = "month"
    first, last = period_range(period, start=start, end=end)
    data = services.campaigns(first, last)
    manual = AdSpend.objects.filter(source=AdSpend.Source.MANUAL)
    if first:
        manual = manual.filter(date__gte=first, date__lte=last)
    ever = services.campaign_groups()  # everything ever spent on ads, per group, past expense included
    for g in ever:
        g["ever"] = g["spend"] + g["past"]
    ever_total = sum((g["ever"] for g in ever), 0)
    return render(request, "marketing/campaigns.html", {
        **data, "start": first, "end": last, "period": period, "periods": PERIODS, "conn": MetaConnection.get(),
        "ever": ever, "ever_total": ever_total, "meta_patients": services.meta_patients(first, last),
        "manual": manual[:50], "spend_form": SpendForm(), "nav_active": "campaigns",
    })


@admin_only
def spend_edit(request, pk=None):
    """Spend typed by hand (other channels, or before Meta was connected). Meta's own rows can't be edited here."""
    spend = get_object_or_404(AdSpend, pk=pk, source=AdSpend.Source.MANUAL) if pk else AdSpend(source=AdSpend.Source.MANUAL)
    form = SpendForm(request.POST or None, instance=spend)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, _("Spend saved."))
        return redirect("marketing:campaigns")
    return render(request, "marketing/spend_form.html", {"form": form, "spend": spend, "nav_active": "campaigns"})


@require_POST
@admin_only
def spend_delete(request, pk):
    """A typing mistake in a hand-entered spend can be removed. Spend synced from Meta can't."""
    spend = get_object_or_404(AdSpend, pk=pk, source=AdSpend.Source.MANUAL)
    spend.delete()
    messages.success(request, _("Spend removed."))
    return redirect("marketing:campaigns")
