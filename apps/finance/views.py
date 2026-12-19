from decimal import Decimal, InvalidOperation
import time
import uuid
from datetime import date

from django.contrib import messages
from django.core import signing
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy
from django.views.decorators.http import require_GET, require_POST

from apps.accounts import privileges
from apps.backups.views import owner_required
from apps.core.http import next_url, open_stored, served_type
from apps.core.models import ClinicSettings
from apps.core.money import plain_amount
from apps.people.models import Person

from . import pdf, services
from .forms import CATEGORY_MODULES, ClinicCostForm, DoctorPayoutForm, ExpectedPaymentForm, ExpenseForm, TakePaymentForm
from .models import ClinicCost, DoctorPayout, Expense, Payment, to_eur
from apps.people.access import admin_only, check, is_admin, person_for


def _date(text):
    try:
        return date.fromisoformat(text)
    except (TypeError, ValueError):
        return None


def _period(request):
    """(period, start, end) from ?period= or ?from=&to=."""
    period = request.GET.get("period", "month")
    start, end = _date(request.GET.get("from")), _date(request.GET.get("to"))
    if start and end:
        period = "custom"
    elif period not in dict(services.PERIODS):
        period = "month"
    return period, start, end


def overview(request):
    """Finances for the whole clinic: key figures, 12 months, breakdowns, every patient, who still owes.
    Staff open their own doctor's money instead (with the doctor's code)."""
    if not is_admin(request.user):
        if request.user.has_perm("finance.add_dayclose"):
            return redirect("finance:month_close")
        return redirect("finance:mine")
    period, start, end = _period(request)
    if request.GET.get("export") == "csv":  # the Owner's, or who holds "export" (ID9)
        privileges.require(request.user, "export")
        first, last = services.period_range(period, start=start, end=end)
        response = HttpResponse(services.export_csv(first, last, owner=request.user.is_superuser),
                                content_type="text/csv; charset=utf-8")
        name = f"finances-{first or 'all'}-{last or 'time'}.csv"
        response["Content-Disposition"] = f'attachment; filename="{name}"'
        return response
    data = services.clinic_overview(period, start=start, end=end)
    data["breakdowns"] = [  # three cards of the same shape: who did the work, how it came, where it went
        (_("Received by doctor"), data["by_doctor"], _("No payments in this period."), "in"),
        (_("How patients paid"), data["by_method"], _("No payments in this period."), "in"),
        (_("Where the money went"), data["cost_groups"], _("No costs in this period."), "out"),
    ]
    return render(request, "finance/overview.html", {**data, "period": period, "periods": services.PERIODS,
                                                     "query": request.GET.urlencode(), "nav_active": "finance"})


@admin_only
def received(request):
    """Received → every payment behind the figure: who paid, how, and when it was entered in the CRM."""
    from django.contrib.contenttypes.models import ContentType

    from apps.audit.models import AuditLog

    from . import ledger

    period, start, end = _period(request)
    first, last = services.period_range(period, start=start, end=end)
    payments = list(services.paid_in(first, last))
    entered = dict(AuditLog.objects.filter(content_type=ContentType.objects.get_for_model(Payment), action=AuditLog.Action.CREATE,
                                           object_id__in=[str(p.pk) for p in payments]).values_list("object_id", "at"))
    for p in payments:
        p.entered = entered.get(str(p.pk))
    return render(request, "finance/received.html", {
        "payments": payments, "totals": ledger.received(payments), "start": first, "end": last,
        "period": period, "periods": services.PERIODS, "query": request.GET.urlencode(), "nav_active": "finance"})


@admin_only
def costs(request):
    """Clinic costs (water, electricity, implants...) of the period."""
    period, start, end = _period(request)
    first, last = services.period_range(period, start=start, end=end)
    items = list(services._in(ClinicCost.objects.all(), first, last))  # cancelled ones listed (to reopen), not counted
    patient_costs = services._in(services.clinic_expenses().select_related("person", "doctor"), first, last)
    return render(request, "finance/costs.html", {
        "costs": items, "total": sum((c.amount_eur or services.ZERO for c in items if c.status != "cancelled"), services.ZERO),
        "report": services.cost_report(first, last), "patient_costs": patient_costs,
        "start": first, "end": last, "period": period, "periods": services.PERIODS, "query": request.GET.urlencode(),
        "nav_active": "finance"})


def _bill_rows(post):
    """The check screen's lines as typed: (rows, error)."""
    rows = []
    for when, text, ref, value, choice in zip(post.getlist("date"), post.getlist("description"), post.getlist("reference"),
                                              post.getlist("amount"), post.getlist("choice")):
        try:
            money_value = Decimal(plain_amount(value)) if value.strip() else None
            day = date.fromisoformat(when) if when else None
        except (InvalidOperation, ValueError):
            return [], True
        if money_value is not None and (money_value <= 0 or money_value != money_value.quantize(Decimal("0.01"))):
            return [], True
        if money_value:
            rows.append({"date": day, "description": text.strip(), "reference": ref.strip(), "amount": money_value,
                         "choice": choice})
    return rows, False


@admin_only
def lab_bill(request):
    """Finances → Clinic costs → Upload lab bill (1.5, L1b): read the PDF, match every line to the costs already
    recorded, then confirm once: linked costs point at the bill, only new lines become (unpaid) costs."""
    from . import lab_bill as bill
    from .models import SupplierInvoice

    if request.method == "POST" and request.FILES.get("pdf"):
        from apps.documents.services import MAX_MB

        if request.FILES["pdf"].size > MAX_MB * 1024 * 1024:
            messages.error(request, _("The file is larger than %(mb)s MB.") % {"mb": MAX_MB})
            return redirect("finance:lab_bill")
        data = request.FILES["pdf"].read()
        if not data.startswith(b"%PDF-"):
            messages.error(request, _("Upload the lab's bill as a PDF."))
            return redirect("finance:lab_bill")
        text = bill.read_pdf(data)
        lines, total = bill.parse(text)
        path = bill.keep_pdf(data)
        if done := SupplierInvoice.objects.filter(document=path).first():
            messages.warning(request, _("This bill was already confirmed (%(bill)s): saving it again adds nothing.")
                             % {"bill": done})
        request.session["lab_bill"] = {"path": path, "number": bill.number(text), "supplier": "", "date": "",
                                       "currency": "ALL", "kind": "", "lines": [
            {**r, "date": r["date"].isoformat() if r["date"] else "", "amount": str(r["amount"]), "choice": ""} for r in lines],
            "total": str(total) if total is not None else ""}
        if not lines:
            messages.warning(request, _("No lines could be read (a scanned bill?): type them below."))
        return redirect("finance:lab_bill")
    pending = request.session.get("lab_bill")
    if request.method == "POST" and pending and request.POST.get("action") in ("match", "save"):
        rows, bad = _bill_rows(request.POST)
        try:
            total = Decimal(plain_amount(request.POST.get("total", ""))) if request.POST.get("total", "").strip() else None
            bill_date = date.fromisoformat(request.POST.get("bill_date", ""))
        except (InvalidOperation, ValueError):
            total, bill_date, bad = None, None, True
        currency = request.POST.get("currency") if request.POST.get("currency") in ("ALL", "EUR") else "ALL"
        head = {"supplier": request.POST.get("supplier", ""), "number": request.POST.get("number", ""),
                "date": bill_date, "currency": currency, "total": total, "kind": request.POST.get("kind", ""),
                "accept": bool(request.POST.get("accept"))}
        if (SupplierInvoice.key(head["supplier"]), currency) != (SupplierInvoice.key(pending.get("supplier", "")),
                                                                 pending.get("currency")):
            for r in rows:  # another supplier or currency: the earlier suggestions no longer apply
                r["choice"] = "" if request.POST["action"] == "match" else r["choice"]
        if bad:
            messages.error(request, _("Check the amounts and dates. Nothing was saved."))
        else:
            request.session["lab_bill"] = pending = {**pending, **head, "date": bill_date.isoformat(),
                                                     "total": str(total) if total is not None else "", "lines": [
                {**r, "date": r["date"].isoformat() if r["date"] else "", "amount": str(r["amount"])} for r in rows]}
            if request.POST["action"] == "save":
                try:
                    invoice, created = bill.confirm(head, rows, pending["path"], request.user)
                except ValidationError as exc:
                    messages.error(request, " ".join(exc.messages))
                else:
                    request.session.pop("lab_bill", None)
                    if created:
                        new = sum(r["choice"] == "new" for r in rows)
                        linked = sum(r["choice"] not in ("new", "skip") for r in rows)
                        messages.success(request, _("Bill %(bill)s confirmed: %(linked)s costs linked, %(new)s new.")
                                         % {"bill": invoice, "linked": linked, "new": new})
                    else:
                        messages.warning(request, _("Bill %(bill)s was already confirmed: nothing new was saved.") % {"bill": invoice})
                    return redirect("finance:costs")
    lines = []
    for r in (pending or {}).get("lines", []):
        row = {**r, "amount": Decimal(r["amount"])}
        row["options"], suggested, row["warning"] = bill.candidates(row, pending.get("supplier", ""), pending.get("currency", "ALL"))
        row["choice"] = r.get("choice") or suggested
        row["targets"] = [(bill.target(c), c) for c in row["options"]]
        lines.append(row)
    total = Decimal(pending["total"]) if pending and pending.get("total") else None
    counted = sum((r["amount"] for r in lines if r["choice"] != "skip"), Decimal(0))
    return render(request, "finance/lab_bill.html", {
        "pending": pending, "lines": lines, "blank": range(3), "sum": counted, "total": total,
        "nav_active": "finance"})


@admin_only
def cost_document(request, pk):
    cost = get_object_or_404(ClinicCost.all_objects, pk=pk)
    if not cost.document:
        raise Http404
    content_type = served_type(cost.document.name)  # L1: a photographed bill too, not only the lab's PDF
    response = FileResponse(open_stored(cost.document), content_type=content_type,
                            as_attachment=content_type == "application/octet-stream")
    response["Cache-Control"] = "private, no-store"
    return response


@admin_only
def bills_received(request):
    """Finances → Lab bills received (L1): the bills the lab mailbox read by itself, those waiting with their reason and
    next step (Try again, Open in the bill check, Set aside), and the saved ones still owed (Paid by bank transfer)."""
    from django.db.models import Q
    from django.utils import timezone

    from . import bill_intake
    from . import lab_bill as bill
    from .models import BillIntake, CostMethod, SupplierInvoice

    from apps.clinic import scans

    hidden = scans.hidden_codes(request)  # ID7: a bill that names an Owner-only patient's order is the Owner's
    if request.method == "POST":
        action = request.POST.get("action", "")
        if action == "pay":
            invoice = get_object_or_404(SupplierInvoice, pk=request.POST.get("invoice") or 0)
            changed = bill.pay(invoice, CostMethod.TRANSFER, timezone.localdate(), request.user)
            messages.success(request, _("Bill %(bill)s paid by bank transfer: %(n)s costs.") % {"bill": invoice, "n": changed})
            return redirect("finance:bills_received")
        intake = get_object_or_404(BillIntake, pk=request.POST.get("intake") or 0)  # a second press finds it done
        if scans.is_hidden(intake, hidden):
            raise Http404
        if action == "retry":
            intake = bill_intake.retry(intake, request.user)
            if intake.status == BillIntake.Status.REVIEW:
                messages.warning(request, intake.reason_text)
            else:
                messages.success(request, _("Bill %(bill)s saved.") % {"bill": intake.invoice})
        elif action == "dismiss":
            bill_intake.dismiss(intake, request.user)
        elif action == "open" and intake.document.name:  # the manual check, with this PDF already read
            with open_stored(intake.document) as fh:
                lines, total = bill.parse(bill.read_pdf(fh.read()))
            data = intake.data or {}
            request.session["lab_bill"] = {
                "path": intake.document.name, "number": data.get("number", ""), "supplier": data.get("supplier", ""),
                "date": data.get("date", ""), "currency": data.get("currency") or "ALL", "kind": "",
                "total": str(total) if total is not None else "",
                "lines": [{**r, "date": r["date"].isoformat() if r["date"] else "", "amount": str(r["amount"]),
                           "choice": ""} for r in lines]}
            return redirect("finance:lab_bill")
        return redirect("finance:bills_received")
    owed = []  # every bill still owed, however old or many (L1 review: never cut before filtering)
    unpaid = Q(expenses__status="planned") | Q(costs__status="planned")
    for invoice in SupplierInvoice.objects.filter(unpaid).distinct().order_by("date", "pk").prefetch_related("expenses", "costs"):
        invoice.owed = sum((c.amount for c in [*invoice.expenses.all(), *invoice.costs.all()] if c.status == "planned"),
                           Decimal(0))
        owed.append(invoice)
    return render(request, "finance/bills_received.html", {
        "waiting": [b for b in BillIntake.objects.filter(status=BillIntake.Status.REVIEW) if not scans.is_hidden(b, hidden)],
        "recent": [b for b in BillIntake.objects.exclude(status=BillIntake.Status.REVIEW).select_related("invoice")[:30]
                   if not scans.is_hidden(b, hidden)],
        "owed": owed, "nav_active": "finance"})


@admin_only
def bill_received_document(request, pk):
    from .models import BillIntake

    from apps.clinic import scans

    intake = get_object_or_404(BillIntake, pk=pk)
    if not intake.document or scans.is_hidden(intake, scans.hidden_codes(request)):
        raise Http404
    response = FileResponse(open_stored(intake.document), content_type="application/pdf")
    response["Cache-Control"] = "private, no-store"
    return response


COST_KINDS = [gettext_lazy("Water"), gettext_lazy("Electricity"), gettext_lazy("Rent"), gettext_lazy("Salaries"),
              gettext_lazy("Implants and materials"), gettext_lazy("Dental lab"), gettext_lazy("Phone and internet"),
              gettext_lazy("X-ray / scan"), gettext_lazy("Food"), gettext_lazy("Medicines"), gettext_lazy("Materials"),
              gettext_lazy("Transfer / taxi"), gettext_lazy("Hotel"), gettext_lazy("Other")]


@admin_only
def cost_edit(request, pk=None):
    cost = get_object_or_404(ClinicCost.all_objects, pk=pk) if pk else ClinicCost()  # bills are in lek
    if request.method == "POST" and pk and "archive" in request.POST:
        try:  # F1c: a cash cost of a closed day is neither archived nor brought back
            cost.restore() if cost.is_archived else cost.archive()
        except ValidationError as exc:
            messages.error(request, " ".join(exc.messages))
        else:
            messages.success(request, _("Restored.") if cost.archived_at is None
                             else _("Archived. Nothing was deleted; it can be restored."))
        return redirect("finance:costs")
    form = ClinicCostForm(request.POST or None, request.FILES or None, instance=cost)
    key = request.POST.get("request_key") or uuid.uuid4().hex  # L1: the same page sends the same key again
    if request.method == "POST" and form.is_valid():
        try:
            services.save_clinic_cost(form.save(commit=False), request_key=None if pk else key[:64])
        except ValidationError as exc:
            form.add_error(None, exc)
        else:
            messages.success(request, _("Saved."))
            return redirect("finance:costs")
    used = ClinicCost.all_objects.values_list("kind", flat=True).distinct()
    return render(request, "finance/cost_form.html", {
        "form": form, "cost": cost, "kinds": sorted({str(k) for k in COST_KINDS} | set(used)), "request_key": key,
        "nav_active": "finance"})


def _payment_page(request, person, payment):
    """An amount "to be paid at the next visit" (a reminder, not money) may change; a posted payment never does
    (F1b): it is shown read-only, and only Kartela support corrects it (manage.py finance_support)."""
    form = None
    if payment.status == Payment.Status.EXPECTED:
        form = ExpectedPaymentForm(request.POST or None, instance=payment, person=person)
        if request.method == "POST" and form.is_valid():
            form.save()
            messages.success(request, _("Saved."))
            return redirect(_expenses_tab(person.pk))
    elif request.method == "POST":
        raise PermissionDenied
    return render(request, "finance/payment_form.html", {
        "form": form, "person": person, "payment": payment, "nav_active": "patients" if person.is_patient else "leads",
        "methods": Payment.Method.choices,
        "correctable": privileges.has(request.user, "closed_day") and payment.status == Payment.Status.PAID
        and not payment.is_archived
        and payment.kind in (Payment.Kind.PAYMENT, Payment.Kind.DEPOSIT) and not payment.corrections.exists(),
    })


REVIEW_SALT, REVIEW_SECONDS = "finance.payment-review", 30 * 60


def payment_create(request, person_pk):
    """F1b: Money tab → + Payment. Always today (never backdated). First a preview: patient, amount, currency, method,
    what goes on the visit and what stays credit, a rate when the visit is in another currency, the 10-minute
    look-alike warning; then Save posts it through the ledger with the page's request key (a double press saves once)."""
    import uuid

    from django.core.exceptions import ValidationError
    from django.utils import timezone

    from . import ledger

    person = person_for(request, person_pk)
    initial = {"currency": ClinicSettings.get().default_currency}
    if (visit := request.GET.get("visit", "")).isdigit():
        initial["visit"] = person.visits.filter(pk=int(visit)).first()
    form = TakePaymentForm(request.POST or None, initial=initial, person=person)
    plan, review, key = None, "", request.POST.get("request_key") or uuid.uuid4().hex
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        if data["currency"] != "USD":  # euros and lek keep their euro value of the day for the reports
            try:
                to_eur(data["amount"], data["currency"])
            except ValidationError as exc:
                form.add_error("currency", exc)
    if request.method == "POST" and form.is_valid():
        if data["later"]:
            Payment.objects.create(person=person, is_sample=person.is_sample, status=Payment.Status.EXPECTED,
                                   amount=data["amount"], currency=data["currency"], method=data["method"],
                                   visit=data["visit"], note=data["note"], date=timezone.localdate())
            messages.success(request, _("Saved: to be paid at the next visit (not counted as paid yet)."))
            return redirect(_expenses_tab(person.pk))
        # Save posts only what was reviewed: the page's values and the allocation, signed at the check and checked
        # again under the ledger's locks. Anything else shows a fresh check and posts nothing (Codex, 13.12).
        values = {"person": person.pk, "key": key, "amount": str(ledger.rnd(data["amount"], data["currency"])), "currency": data["currency"],
                  "method": data["method"], "visit": data["visit"].pk if data["visit"] else None,
                  "rate": str(data["rate"].normalize()) if data["rate"] is not None else None, "note": data["note"]}
        try:
            reviewed = signing.loads(request.POST.get("review", ""), salt=REVIEW_SALT, max_age=REVIEW_SECONDS)
        except signing.BadSignature:
            reviewed = None
        try:
            if request.POST.get("confirm") and (not reviewed or reviewed["values"] != values):
                form.add_error(None, _("Something changed after the check. Look at the new check and save again."))
            elif request.POST.get("confirm"):
                payment = ledger.post(person, data["amount"], data["currency"], visit=data["visit"],
                                      applied_rate=data["rate"], method=data["method"], request_key=key[:64],
                                      confirm_duplicate=bool(request.POST.get("second")), note=data["note"],
                                      expect=reviewed["plan"])
                messages.success(request, _("Payment %(number)s saved. If something is wrong, ask Kartela support with "
                                            "this number: a saved payment is corrected only by support.")
                                 % {"number": payment.number})
                return redirect(_expenses_tab(person.pk))
            plan = ledger.preview(person, data["amount"], data["currency"], data["visit"], data["rate"])
        except (ledger.Duplicate, ledger.Changed) as exc:
            form.add_error(None, exc)
            plan = ledger.preview(person, data["amount"], data["currency"], data["visit"], data["rate"])
        except ValidationError as exc:
            form.add_error(None, exc)
        if plan and not plan["needs_rate"]:
            review = signing.dumps({"values": values, "plan": ledger.summary(plan)}, salt=REVIEW_SALT)
    return render(request, "finance/payment_new.html", {
        "form": form, "person": person, "plan": plan, "request_key": key, "review": review, "today": timezone.localdate(),
        "method_label": dict(Payment.Method.choices).get(form.cleaned_data.get("method")) if plan else None,
        "nav_active": "patients" if person.is_patient else "leads",
    })


def payment_edit(request, pk):
    payment = get_object_or_404(Payment.all_objects.select_related("person"), pk=pk)
    return _payment_page(request, check(request, payment.person), payment)


@require_POST
def payment_correct(request, pk):
    """The Owner or who holds "closed_day" (owner, 2026-12-18; ID9): change a saved payment's amount or method, or
    remove it. Never an edit of the row: a reversal cancels it and, for a change, the new amount is posted again
    (ledger.correct), with the reason and who did it; closed days, receipts and reports stay right."""
    from decimal import Decimal, InvalidOperation

    from django.core.exceptions import ValidationError

    from . import ledger

    privileges.require(request.user, "closed_day")  # ID9: the Owner, or who holds it
    payment = get_object_or_404(Payment.objects.select_related("person"), pk=pk)
    check(request, payment.person)
    amount = None
    if request.POST.get("action") == "change":
        try:
            amount = Decimal(request.POST.get("amount", "").replace(",", "."))
        except InvalidOperation:
            amount = Decimal("0")
        if not amount.is_finite() or amount <= 0 or amount != amount.quantize(Decimal("0.01")):
            messages.error(request, _("Write the new amount."))
            return redirect("finance:payment_edit", pk=pk)
    method = request.POST.get("method") if request.POST.get("method") in Payment.Method.values else None
    try:
        ledger.correct(payment, reason=request.POST.get("reason", ""), by=request.user.get_username(), amount=amount,
                       method=method)
    except ValidationError as exc:
        messages.error(request, " ".join(exc.messages))
        return redirect("finance:payment_edit", pk=pk)
    messages.success(request, _("Payment changed.") if amount is not None else _("Payment removed."))
    return redirect(_expenses_tab(payment.person_id))


@require_POST
def payment_archive(request, pk):
    """Only a reminder "to be paid at the next visit" is archived; a posted payment never is (F1b)."""
    payment = get_object_or_404(Payment.all_objects.select_related("person"), pk=pk)
    check(request, payment.person)
    if payment.status != Payment.Status.EXPECTED:
        raise PermissionDenied
    if request.POST.get("restore"):
        payment.restore()
        messages.success(request, _("Restored."))
    else:
        payment.archive()
        messages.success(request, _("Payment archived. Nothing was deleted; it can be restored."))
    return redirect(_expenses_tab(payment.person_id))


@require_POST
def payment_mark_paid(request, pk):
    """An amount that was to be paid at the visit has now been paid: one tap, dated today, through the ledger."""
    from django.core.exceptions import ValidationError

    from . import ledger

    payment = get_object_or_404(Payment.objects.select_related("person"), pk=pk)
    check(request, payment.person)
    method = request.POST.get("method") if request.POST.get("method") in Payment.Method.values else None
    try:
        ledger.settle_expected(payment, method=method)
    except ValidationError as exc:
        messages.error(request, " ".join(exc.messages))
    else:
        messages.success(request, _("Marked as paid."))
    return redirect(next_url(request, _expenses_tab(payment.person_id)))


@require_GET
def payment_receipt(request, pk):
    """A payment receipt PDF in the patient's language, made from the payment each time."""
    payment = get_object_or_404(Payment.all_objects.select_related("person", "visit"), pk=pk)
    check(request, payment.person)
    response = HttpResponse(pdf.receipt_pdf(payment), content_type="application/pdf")
    disposition = "attachment" if request.GET.get("download") else "inline"
    response["Content-Disposition"] = f'{disposition}; filename="{pdf.receipt_filename(payment)}"'
    response["Cache-Control"] = "private, no-store"
    return response


def _expenses_tab(person_pk):
    return f"{reverse('people:detail', args=[person_pk])}?tab=money"


def _page(request, person, expense, back=None):
    """L1: one "+ Cost" page, from the Money tab or from a visit (patient, visit, date and currency filled in)."""
    form = ExpenseForm(request.POST or None, request.FILES or None, instance=expense, person=person, user=request.user)
    key = request.POST.get("request_key") or uuid.uuid4().hex  # the same page sends the same key again
    if request.method == "POST" and form.is_valid():
        from apps.visits.services import travel_saved

        try:
            if expense.pk:
                saved = form.save()
            else:
                billed = form.cleaned_data.get("bill_patient")
                saved = services.save_expense(form.save(commit=False), user=request.user, request_key=key[:64],
                                              bill_price=form.cleaned_data.get("bill_price") if billed else None,
                                              bill_name=form.cleaned_data.get("description"))
        except ValidationError as exc:
            form.add_error(None, exc)
        else:
            travel_saved(saved)
            messages.success(request, _("Expense saved."))
            return redirect(back or _expenses_tab(person.pk))
    visits = {v.pk: {"currency": v.currency} for v in person.visits.all()}
    return render(request, "finance/expense_form.html", {
        "form": form, "person": person, "expense": expense, "request_key": key, "visit_currencies": visits,
        "back": back or _expenses_tab(person.pk), "nav_active": "patients" if person.is_patient else "leads",
    })


def create(request, person_pk):
    person = person_for(request, person_pk)
    if module := CATEGORY_MODULES.get(request.GET.get("category")):  # "+ Flight" from an old link or tab
        from apps.core import modules

        modules.require(module)
    expense = Expense(person=person, is_sample=person.is_sample, currency=ClinicSettings.get().default_currency,
                      category=request.GET.get("category") if request.GET.get("category") in Expense.Category.values else "")
    back, visit_pk = None, request.GET.get("visit", "")
    visit = person.visits.filter(pk=visit_pk).first() if visit_pk.isdigit() else None
    if visit:
        expense.visit, expense.currency = visit, visit.currency  # L1: from the visit
        expense.date = visit.date or expense.date
        back = f"{reverse('people:detail', args=[person.pk])}?tab=visits"
    return _page(request, person, expense, back)


def edit(request, pk):
    expense = get_object_or_404(Expense.all_objects.select_related("person"), pk=pk)
    return _page(request, check(request, expense.person), expense)


@require_POST
def archive(request, pk):
    expense = get_object_or_404(Expense.all_objects.select_related("person"), pk=pk)
    check(request, expense.person)
    try:  # F1c: a cash cost of a closed day is neither archived nor brought back
        expense.restore() if request.POST.get("restore") else expense.archive()
    except ValidationError as exc:
        messages.error(request, " ".join(exc.messages))
    else:
        messages.success(request, _("Restored.") if request.POST.get("restore")
                         else _("Expense archived. Nothing was deleted; it can be restored."))
    return redirect(_expenses_tab(expense.person_id))


@require_GET
def receipt(request, pk):
    expense = get_object_or_404(Expense.all_objects.select_related("person"), pk=pk)
    check(request, expense.person)
    if not expense.receipt:
        raise Http404
    content_type = served_type(expense.receipt.name)
    response = FileResponse(open_stored(expense.receipt), content_type=content_type,
                            as_attachment=content_type == "application/octet-stream")
    response["Cache-Control"] = "private, no-store"
    return response


@require_POST
def use_credit(request, pk):
    """F1a: the visit's "Use credit": the patient's unused money in the visit's currency, oldest first, up to what the
    visit still needs. Not money received (that was counted the day it came in)."""
    from django.core.exceptions import ValidationError

    from apps.visits.models import Visit

    from . import ledger

    visit = get_object_or_404(Visit.objects.select_related("person"), pk=pk)
    person = check(request, visit.person)
    try:
        made = ledger.use_credit(person, visit, user=request.user)
    except ValidationError as exc:
        messages.error(request, " ".join(exc.messages))
    else:
        messages.success(request, _("Credit used on the visit.") if made else _("No credit in this currency to use."))
    return redirect(f"{reverse('people:detail', args=[person.pk])}?tab=visits")


def month_close(request):
    from calendar import monthrange
    from datetime import timedelta

    from django.core.exceptions import PermissionDenied, ValidationError
    from django.http import HttpResponseBadRequest
    from django.utils import timezone
    from django.utils.translation import get_language

    from . import ledger
    from .models import DayClose

    if not request.user.has_perm("finance.add_dayclose"):
        raise PermissionDenied
    today = timezone.localdate()
    month = request.GET.get("month", today.strftime("%Y-%m"))
    try:
        first = date.fromisoformat(month + "-01")
        if first.strftime("%Y-%m") != month or first.year < 1900:
            raise ValueError
    except ValueError:
        return HttpResponseBadRequest()
    day = first.replace(day=monthrange(first.year, first.month)[1])
    closed = DayClose.objects.filter(day=day).first()
    prior = DayClose.objects.filter(day__lt=day).order_by("-day").first()
    since = max(first, prior.day + timedelta(days=1)) if prior else first
    start = ledger.opening(day)
    moves = ledger.day_totals(day, since=since)
    currencies = sorted(set(moves) | set(start) | {ClinicSettings.get().default_currency})
    zero = dict.fromkeys(ledger.MOVES, Decimal("0"))
    rows = [{"currency": c, "opening": start.get(c, Decimal("0")), **zero, **moves.get(c, {}),
             "expected": ledger.expected(start.get(c, Decimal("0")), {**zero, **moves.get(c, {})})} for c in currencies]
    if request.method == "POST" and not closed:
        try:
            counted = {c: Decimal(plain_amount(request.POST.get("counted_" + c, ""))) for c in currencies}
            if any(not v.is_finite() or v < 0 or v > Decimal("999999999999") or ledger.rnd(v,c) != v
                   for c,v in counted.items()):
                raise InvalidOperation
            ledger.close_day(day, counted, user=request.user, note=request.POST.get("note", ""), monthly=True)
        except (InvalidOperation, ValueError):
            messages.error(request, _("Write the counted cash as a number."))
        except ValidationError as exc:
            messages.error(request, " ".join(exc.messages))
        else:
            return redirect(f"{reverse('finance:month_close')}?month={month}")
    title = {"sq": "Mbyll muajin", "it": "Chiudi mese"}.get(get_language(), "Close month")
    return render(request, "finance/day_close.html", {"day": day, "rows": rows, "closed": closed,
                  "month": month, "since": since, "title": title, "ready": day <= today, "nav_active": "finance"})


@admin_only
@require_GET
def day_close(request):
    """Historical daily reconciliation is read-only. New closes use month_close."""
    from django.utils import timezone

    from . import ledger
    from .models import DayClose

    try:
        day = date.fromisoformat(request.GET.get("day", timezone.localdate().isoformat()))
    except ValueError:
        day = timezone.localdate()
    closed = DayClose.objects.filter(day=day).first()
    moves, start = ledger.day_totals(day), ledger.opening(day)
    currencies = sorted(set(moves) | set(start) | {ClinicSettings.get().default_currency})
    zero = dict.fromkeys(ledger.MOVES, Decimal("0"))
    rows = [{"currency": c, "opening": start.get(c, Decimal("0")), **zero, **moves.get(c, {}),
             "expected": ledger.expected(start.get(c, Decimal("0")), {**zero, **moves.get(c, {})})} for c in currencies]
    return render(request, "finance/day_close.html", {"day": day, "rows": rows, "closed": closed,
                                                       "nav_active": "finance"})


@admin_only
def doctors(request):
    """Finances → Doctors: each doctor's share of what patients paid, what the clinic paid them, what one doctor owes
    another, and the payments to doctors."""
    form = DoctorPayoutForm(request.POST if request.POST.get("action") == "pay" else None)
    if request.method == "POST":
        if request.POST.get("action") == "archive":
            payout = get_object_or_404(DoctorPayout, pk=request.POST.get("pk"))
            try:
                payout.archive()
                messages.success(request, _("Archived. Nothing was deleted; it can be restored."))
            except ValidationError as e:  # F3b: confirmed between doctors, support only
                messages.error(request, " ".join(e.messages))
            return redirect(f"{reverse('finance:doctors')}?{request.GET.urlencode()}")
        if form.is_valid():
            form.save()
            messages.success(request, _("Payment to the doctor saved."))
            return redirect(f"{reverse('finance:doctors')}?{request.GET.urlencode()}")
    period, start, end = _period(request)
    first, last = services.period_range(period, start=start, end=end)
    from django.utils import timezone

    from . import agreements as pay

    return render(request, "finance/doctors.html", {
        "pay": pay.period_pay(first, last or timezone.localdate()),
        "period_money": services.doctors_money(first, last), "balance": services.doctors_money(),
        "payouts": services._in(DoctorPayout.objects.select_related("to_doctor", "from_doctor"), first, last),
        "form": form, "start": first, "end": last, "period": period, "periods": services.PERIODS,
        "query": request.GET.urlencode(), "nav_active": "finance"})


@owner_required
def agreements(request):
    """Settings → Doctor agreements (F2b, Owner only, opt-in): the pay methods the clinic uses (own work minus its
    costs, or a wage) and each doctor's terms from a date. The pay shows on Finances → Doctors."""
    from . import agreements as pay
    from .forms import DoctorAgreementForm, PayMethodsForm
    from .models import DayClose, DoctorAgreement

    clinic = ClinicSettings.get()
    action = request.POST.get("action")
    methods_form = PayMethodsForm(request.POST if action == "methods" else None,
                                  initial={"methods": [m for m in clinic.doctor_pay_methods if m in pay.APPROVED]})
    form = DoctorAgreementForm(request.POST if action == "add" else None, methods=pay.enabled())
    if request.method == "POST":
        back = reverse("finance:agreements")
        if action == "methods" and methods_form.is_valid():
            clinic.doctor_pay_methods = methods_form.cleaned_data["methods"]
            clinic.save()
            messages.success(request, _("Saved."))
            return redirect(back)
        if action == "archive":
            agreement = get_object_or_404(DoctorAgreement, pk=request.POST.get("pk"))
            last = DayClose.objects.order_by("-day").values_list("day", flat=True).first()
            if last and agreement.valid_from <= last:  # it set the pay of a closed month
                messages.error(request, _("This agreement covers a closed month, so it stays. To change the terms, add "
                                          "a new agreement from a later date."))
            else:
                agreement.archive()
                messages.success(request, _("Archived. Nothing was deleted; it can be restored."))
            return redirect(back)
        if action == "add" and form.is_valid():
            form.save()
            messages.success(request, _("Agreement saved."))
            return redirect(back)
    return render(request, "finance/agreements.html", {
        "methods_form": methods_form, "form": form, "enabled": pay.enabled(), "approved": pay.APPROVED,
        "agreements": DoctorAgreement.objects.select_related("doctor"), "nav_active": "settings"})


@owner_required
def obligations(request):
    """Finances → Doctors → What is owed (F3a, Owner only, read only): patients' expected balances, the clinic and each
    doctor, and doctor to doctor per direction and currency. Nothing is paid, offset or recorded here."""
    from django.utils import timezone

    from .obligations import reconcile

    period, start, end = _period(request)
    first, last = services.period_range(period, start=start, end=end)
    last = last or timezone.localdate()
    if request.method == "POST":  # F3b: the Owner confirms or rejects a doctor's report
        _decide_report(request, None)
        return redirect(f"{reverse('finance:obligations')}?{request.GET.urlencode()}")
    from .models import DoctorPaymentReport

    return render(request, "finance/obligations.html", {
        "data": reconcile(first, last), "start": first, "end": last, "period": period, "periods": services.PERIODS,
        "reports": DoctorPaymentReport.objects.filter(status=DoctorPaymentReport.Status.PENDING)
        .select_related("from_doctor", "to_doctor"), "nav_active": "finance"})


def _decide_report(request, doctor):
    """F3b: confirm, reject or withdraw one report, as `doctor` (their code is open) or the Owner (None)."""
    from . import obligations as f3

    action, pk = request.POST.get("action"), request.POST.get("pk", "")
    if action not in ("confirm", "reject", "withdraw") or not pk.isdigit():
        raise Http404
    try:
        if action == "confirm":
            f3.confirm(int(pk), request.user, doctor)
            messages.success(request, _("Payment confirmed."))
        else:
            f3.close(int(pk), request.user, doctor, withdraw=action == "withdraw")
            messages.success(request, _("Nothing was paid; the report is closed."))
    except PermissionDenied:
        raise Http404
    except ValidationError as e:
        messages.error(request, " ".join(e.messages))


@require_POST
def my_payment(request):
    """F3b, My money: the doctor whose code is open reports paying another doctor (only an amount, when partial), or
    withdraws their pending report; the receiving doctor confirms or rejects one. Checked again on every request."""
    from . import obligations as f3

    doctor = _unlocked_doctor(request)
    if doctor is None:
        return redirect("finance:mine")
    if request.POST.get("action") != "report":
        _decide_report(request, doctor)
        return redirect("finance:mine")
    to, _sep, currency = request.POST.get("line", "").partition(":")
    text = plain_amount(request.POST.get("amount", ""))
    try:
        amount = Decimal(text) if text else None
    except InvalidOperation:
        amount = Decimal("NaN")
    try:
        if not to.isdigit():
            raise ValidationError(_("Nothing is owed to this doctor in this currency."))
        key = request.POST.get("key", "")
        # the form as my_money drew it (signed): this doctor, this line, this key and the open amount shown
        seen = f3.read_seen(request.POST.get("seen"), doctor, int(to), currency, key)
        f3.report(doctor, int(to), currency, amount, request.user, key, seen)
        messages.success(request, _("Reported. Nothing changes until the doctor who received it or the Owner confirms."))
    except PermissionDenied:
        raise Http404
    except ValidationError as e:
        messages.error(request, " ".join(e.messages))
    return redirect("finance:mine")


UNLOCK_MINUTES = 15  # a doctor's money stays open this long on a shared reception computer
MAX_TRIES = 5


def _unlocked_doctor(request):
    from apps.clinic.models import Doctor

    pk, until = request.session.get("doctor_money") or (None, 0)
    if pk and until > time.time():
        return Doctor.objects.filter(pk=pk, active=True).first()
    return None


def try_code(request):
    """(the doctor whose code was typed or None, the error): at most MAX_TRIES wrong codes per login in 15 minutes."""
    from django.core.cache import cache

    from apps.clinic.models import Doctor

    key = f"doctor-code-tries:{request.user.pk}"
    tries = cache.get(key, 0)
    doctor = Doctor.by_code(request.POST.get("code")) if tries < MAX_TRIES else None
    if doctor:
        cache.delete(key)
        return doctor, ""
    cache.set(key, tries + 1, 15 * 60)
    return None, _("Too many wrong codes. Try again in 15 minutes.") if tries + 1 >= MAX_TRIES else _("Wrong code.")


def my_money(request):
    """Finances for one doctor (owner, 2026-12-11): any login types the doctor's code (Settings → Doctors) and sees
    only that doctor's work, earnings, payments and what other doctors owe them. Closes by itself after 15 minutes."""
    if request.method == "POST":
        if request.POST.get("action") == "lock":
            request.session.pop("doctor_money", None)
            return redirect("finance:mine")
        doctor, error = try_code(request)
        if doctor:
            request.session["doctor_money"] = [doctor.pk, time.time() + UNLOCK_MINUTES * 60]
        else:
            messages.error(request, error)
        return redirect("finance:mine")
    doctor = _unlocked_doctor(request)
    if doctor is None:
        return render(request, "finance/my_code.html", {"nav_active": "finance"})
    period, start, end = _period(request)
    first, last = services.period_range(period, start=start, end=end)

    from .obligations import doctor_lines, form_seen

    between, key = doctor_lines(doctor), uuid.uuid4().hex
    for i, row in enumerate(between, 1):
        row["key"] = f"{key}-{i}"
        row["seen"] = form_seen(doctor, row, row["key"]) if row["out"] else ""
    return render(request, "finance/my_money.html", {
        **services.doctor_statement(doctor, first, last), "period": period, "periods": services.PERIODS,
        "between": between,
        "query": request.GET.urlencode(), "nav_active": "finance"})


def _statement_response(request, doctor):
    period, start, end = _period(request)
    first, last = services.period_range(period, start=start, end=end)
    response = HttpResponse(pdf.statement_pdf(services.doctor_statement(doctor, first, last)), content_type="application/pdf")
    response["Content-Disposition"] = f'inline; filename="{pdf.statement_filename(doctor, first)}"'
    response["Cache-Control"] = "private, no-store"
    return response


@admin_only
def doctor_statement(request, pk):
    """Finances → Doctors → PDF: one doctor's statement for the period on the page."""
    from apps.clinic.models import Doctor

    return _statement_response(request, get_object_or_404(Doctor, pk=pk))


def my_statement(request):
    """The same PDF for the doctor whose code is open on this computer."""
    doctor = _unlocked_doctor(request)
    if doctor is None:
        return redirect("finance:mine")
    return _statement_response(request, doctor)
