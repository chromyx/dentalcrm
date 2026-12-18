import hashlib
import json
import uuid
from datetime import date, timedelta
from decimal import Decimal
from urllib.parse import quote

import segno
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_not_required
from django.core import signing
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.forms import modelformset_factory
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone, translation
from django.utils.translation import gettext as _
from django.views.decorators.clickjacking import xframe_options_sameorigin
from django.views.decorators.http import require_POST
from weasyprint import HTML

from apps.backups.views import owner_required, staff_member_required
from apps.catalogue.models import Service
from apps.core.middleware import CSP
from apps.core.models import ClinicSettings, ExchangeRate
from apps.finance import ledger
from apps.people.access import admin_only, check, is_admin, person_for, visible_people
from apps.people.models import Person
from apps.quotations.forms import errors_text
from apps.quotations.pdf import _logo_data_uri
from apps.quotations.templatetags.money import format_money
from apps.visits.models import Visit

from . import services, to_check
from .forms import (EXTRAS, BaseDoctorFormSet, DoctorForm, LabMailboxForm, MessagingForm, PatientForm, PayDebtsForm, PriceForm, ReceiptForm,
                    RegisterForm, WhatsAppForm, extra_rows, posted, posted_amounts, posted_extras, treatment_rows)
from .models import (Doctor, LabMailbox, LabMessage, Message, MessagingSettings, Receipt, WhatsAppMessage,
                     WhatsAppReply, WhatsAppSettings, doctor_of)

PRINT_LANGUAGE = "sq"  # receipts are always in Albanian (owner, 2026-12-09)


def home(request):
    """Klinika: the big "new patient" button, finding a patient who has been here before, today's appointments, due
    check-up reminders and today's receipts."""
    q = request.GET.get("q", "").strip()
    found = []
    if len(q) >= 2:
        words = Q()
        for word in q.split():
            words &= Q(first_name__icontains=word) | Q(last_name__icontains=word) | Q(phone__contains=word)
        found = visible_people(request, Person.objects.filter(words, merged_into__isnull=True))
        found = found.order_by("last_name", "first_name")[:15]
    receipts = list(visible_people(request, services.today_receipts(), "visit__person__"))
    for r in receipts:
        r.remaining = r.visit.total - services.paid_for(r.visit)
    appointments = visible_people(request, services.today_appointments(), "visit__person__")
    awaiting = visible_people(request, Visit.objects.filter(pricing=Visit.Pricing.AWAITING, archived_at__isnull=True)
                              .select_related("person", "doctor").prefetch_related("items").order_by("-date", "-pk"), "person__")[:20]
    reminders = list(visible_people(request, services.due_reminders(), "person__"))
    clinic = ClinicSettings.get()
    sent = {m.follow_up_id: m for m in Message.objects.filter(follow_up__in=reminders).order_by("updated_at")}
    for f in reminders:
        f.wa_link, f.auto = _whatsapp(f, clinic), sent.get(f.pk)  # N1: the automatic message, if any
    rate = ExchangeRate.current()  # read from the Bank of Albania every weekday: older than a week means it stopped
    rate_old = rate is None or rate.effective_from < timezone.now() - timedelta(days=7)
    from .models import ScanIntake

    me = doctor_of(request.user)  # L2: a doctor sees their own new scans until opened; others the last three days'
    filed = ScanIntake.objects.filter(status=ScanIntake.Status.FILED).select_related("order__person", "order__visit")
    lab = visible_people(request, filed.filter(order__doctor=me, seen_at__isnull=True) if me else
                         filed.filter(received_at__gte=timezone.now() - timedelta(days=3)), "order__person__")
    return render(request, "clinic/home.html", {"q": q, "found": found, "receipts": receipts, "appointments": appointments,
                                                "reminders": reminders, "nav_active": "clinic", "rate": rate,
                                                "rate_old": rate_old, "lab": lab, "awaiting": awaiting,
                                                "to_check": len(to_check.rows(request)) if is_admin(request.user) else None})


def _whatsapp(follow_up, clinic):
    """A wa.me link with the reminder already written in Albanian: staff press Send in WhatsApp (free). Empty without
    a phone number. The automatic messages (apps/clinic/whatsapp.py) say the same."""
    person = follow_up.person
    if not person.whatsapp_url:
        return ""
    values = {"name": person.first_name or person.display_name, "clinic": clinic.name}
    with translation.override(PRINT_LANGUAGE):
        if follow_up.rule_key.startswith("klinika-pay:"):
            values["amount"] = services.still_to_pay(follow_up) or "0"
            text = _("Hello %(name)s, this is %(clinic)s. A reminder that %(amount)s is still to pay. Thank you!") % values
        else:
            text = _("Hello %(name)s, this is %(clinic)s. It is time for your check-up: write or call us to book an "
                     "appointment. Thank you!") % values
    return f"{person.whatsapp_url}?text={quote(text)}"


EVERYDAY = ["otturazione carie grado 2", "otturazione carie grado 3", "devitalizzazione del dente", "pulizia dentale",
            "pulizia dei denti", "estrazione normale", "estrazione dente del giudizio", "corona definitiva in zirconia",
            "sbiancamento", "sbiancamento dei denti"]  # until Klinika has its own history (Italian names, as in the price list)


def _quick_services(data, count=8):
    """One-tap treatment buttons: the ones most used in Klinika visits, then everyday local treatments."""
    from django.db.models import Count

    from apps.visits.models import VisitItem

    used = (VisitItem.objects.filter(service__active=True, visit__receipt__isnull=False).values("service")
            .annotate(n=Count("id")).order_by("-n").values_list("service", flat=True)[:count])
    ids = [str(pk) for pk in used if str(pk) in data]
    everyday = {s.name_it.strip().lower(): str(s.pk) for s in Service.objects.filter(active=True)}
    ids += [everyday[n] for n in EVERYDAY if n in everyday and everyday[n] in data and everyday[n] not in ids]
    quick, names = [], set()
    for pk in ids:  # two price-list rows with the same Albanian name (two cleanings) give one button
        if data[pk]["name"] not in names:
            names.add(data[pk]["name"])
            quick.append((pk, data[pk]["name"]))
    return quick[:count]


def _service_data():
    """Treatments for the quick list: Albanian name (else Italian), the local lek price when the price list has one, and
    the euro price (converted to lek on the page when there is no lek price)."""
    return {str(s.pk): {"name": s.tr("name", "sq"), "eur": str(s.price), "lek": "" if s.price_lek is None else str(s.price_lek)}
            for s in Service.objects.filter(active=True).select_related("category").order_by("category__order", "order", "name_en")}


def register(request):
    """Klinika → New patient: the name is enough. "Save and start the visit" goes straight on to the visit."""
    form = PatientForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        person = services.new_patient(**form.cleaned_data)
        if request.POST.get("action") == "visit":
            return redirect("clinic:register_for", person_pk=person.pk)
        messages.success(request, _("Saved. %(name)s is in Patients; the rest can be filled in later.")
                         % {"name": person.display_name})
        return redirect("people:detail", pk=person.pk)
    return render(request, "clinic/patient_new.html", {"form": form, "nav_active": "clinic"})


def _registration(request, person):
    signed = request.POST.get("registration")
    if not signed:  # older clients submit without a form token
        return None, ""
    try:
        actor, patient, key = signing.loads(signed, salt="clinic.register")
    except signing.BadSignature:
        raise ValidationError(_("Invalid request."))
    if (actor, patient) != (request.user.pk, person.pk):
        raise ValidationError(_("Invalid request."))
    fields = sorted((name, values) for name, values in request.POST.lists() if name != "csrfmiddlewaretoken")
    digest = hashlib.sha256(json.dumps(fields).encode())
    for upload in request.FILES.getlist("photos"):
        file_hash = hashlib.sha256()
        for chunk in upload.chunks():
            file_hash.update(chunk)
        upload.seek(0)
        digest.update(file_hash.digest())
    return key, digest.hexdigest()


def visit_new(request, person_pk):
    """Klinika → the visit: who did what to which teeth, prices only if known, photos, next appointment, check-up.
    "Save the visit" keeps it waiting for its price (or confirms it when every treatment has one); "Save and take
    payment" goes on to Calculate the total."""
    person = person_for(request, person_pk)
    mine = doctor_of(request.user)
    initial = {"doctor": mine}
    day = timezone.localdate()
    try:  # Q1-4: a visit saved for another day finishes that day's booking, so offer that day's appointments
        day = date.fromisoformat(request.POST.get("date", ""))
    except ValueError:
        pass
    candidates = list(services.available_bookings(person, day).select_related("visit__doctor"))
    choices = [(services.booking_version(a), f"{timezone.localtime(a.starts_at):%H:%M} · {a.visit.doctor or '—'}")
               for a in candidates]
    selected = request.POST.get("booking", "")
    if request.method == "GET":
        target = request.GET.get("appointment")
        if target:
            appointment = get_object_or_404(services.available_bookings(person, timezone.localdate()), pk=target if target.isdecimal() else 0)
            selected = services.booking_version(appointment)
            initial["doctor"] = appointment.visit.doctor or mine
        elif len(choices) == 1:
            selected = choices[0][0]
            initial["doctor"] = candidates[0].visit.doctor or mine
        elif not choices:
            selected = "auto"  # Q1-4: no list shown; the save takes the one booking of the visit's date, if any
    form = RegisterForm(request.POST or None, person=person, initial=initial)
    if request.method == "POST":
        rows, row_errors = treatment_rows(request.POST)
        if form.is_valid() and not row_errors:
            data = form.cleaned_data
            pay = request.POST.get("action") == "pay"
            try:
                key, digest = _registration(request, person)
                if key and not selected:
                    raise ValidationError(_("Select an appointment."))
                visit = services.record_visit(
                    registration_key=key, digest=digest, booking=selected,
                    person=person, rows=rows, doctor=data["doctor"], date=data["date"], currency=data["currency"],
                    photos=request.FILES.getlist("photos"), photo_folder=data["photo_folder"], note=data["note"],
                    next_at=data["next_at"], next_what=data["next_what"], next_chair=data.get("next_chair"), remind_months=data["remind_months"],
                    confirm=not pay, ortho=form.ortho_note())
            except ValidationError as exc:
                messages.error(request, errors_text(exc))
            else:
                if pay:
                    return redirect("clinic:price", pk=visit.pk)
                if visit.is_priced:
                    messages.success(request, _("Saved. Receipt %(number)s is ready to print.") % {"number": visit.receipt.number})
                    return redirect("clinic:receipt", pk=visit.receipt.pk)
                messages.success(request, _("Saved. The visit waits for its price: Calculate the total when it is known."))
                return redirect("people:detail", pk=person.pk)
        else:
            for error in row_errors:
                messages.error(request, error)
            if form.errors:
                messages.error(request, _("Please check the highlighted fields. Nothing was saved."))
    rate = ExchangeRate.current()
    service_data = _service_data()
    return render(request, "clinic/register.html", {
        "registration": request.POST.get("registration") or signing.dumps(
            [request.user.pk, person.pk, str(uuid.uuid4())], salt="clinic.register"),
        "choices": choices, "selected": selected, "choose_booking": bool(choices) or selected not in ("new", "auto"),
        "form": form, "person": person, "service_data": service_data, "quick": _quick_services(service_data),
        "next_options": [(7, _("in 1 week")), (14, _("in 2 weeks")), (30, _("in 1 month")), (91, _("in 3 months"))],
        "nav_active": "clinic", "doctors": form.fields["doctor"].queryset,
        "rate": str(rate.all_per_eur) if rate else "", "posted_rows": _posted_rows(request.POST) if request.method == "POST" else [],
    })


def price(request, pk):
    """Calculate the total (Klinika v2): a price for each treatment or one total for the visit, other costs (preventiv
    patients only), or free, then the payment: all, part, or later with a date, saved with the one button. A confirmed
    total is changed only by an administrator; everyone can take a payment."""
    from apps.finance.services import visit_money
    from apps.people.access import is_admin
    from apps.visits.services import _list_price

    visit = get_object_or_404(Visit.objects.select_related("person", "doctor"), pk=pk)
    check(request, visit.person)
    can_price = not visit.is_priced or is_admin(request.user)
    items = [i for i in visit.items.all() if not i.is_extra]
    # owner, 2026-12-17: taxi, food, hotel… only for patients who came through a preventiv (and visits that have them)
    with_extras = (visit.quotation_version_id is not None or visit.person.quotations.exists()
                   or any(i.is_extra for i in visit.items.all()))
    workers = sorted({i.done_by for i in items if i.done_by is not None}, key=lambda d: (d.order, d.name))
    initial = {"way": "agreed" if visit.agreed_total is not None else "items", "agreed_total": visit.agreed_total,
               "free": visit.pricing == Visit.Pricing.FREE}
    form = PriceForm(request.POST or None, initial=initial)
    check_ = None
    if request.method == "POST":
        prices, wrong = posted_amounts(request.POST, "price_", [i.pk for i in items])
        shares, wrong_shares = posted_amounts(request.POST, "share_", [d.pk for d in workers])
        extras, extra_errors = extra_rows(request.POST) if with_extras else (None, [])
        errors = extra_errors + ([_("A price must be a number from 0, with at most 2 decimals.")] if wrong or wrong_shares else [])
        if form.is_valid() and not errors:
            data, agreed = form.cleaned_data, form.cleaned_data["way"] == "agreed"
            take = request.POST.get("action") in ("pay", SAVE_PAYMENT)

            def run(**more):
                return services.price_and_pay(
                    visit, reprice=can_price, free=data["free"], prices={} if agreed else prices,
                    agreed_total=data["agreed_total"] if agreed else None,
                    shares={d: shares.get(d.pk) for d in workers}, extras=extras,
                    paid=data["paid"] if take else None, method=data["method"], pay_by=data["pay_by"],
                    request_key=request.POST.get("request_key", "")[:60] or None, **more)

            receipt = None
            if take and data["paid"]:  # money moves: first the check, then Save posts only what was checked
                receipt, check_ = _checked_payment(request, visit.person, run)
                if check_:
                    check_["rows"] = [(visit.label, Decimal(check_["plan"]["paid"]), visit.amount_currency,
                                       Decimal(check_["plan"]["left"]) - Decimal(check_["plan"]["paid"]))]
            else:
                try:
                    receipt = run()
                except ValidationError as exc:
                    messages.error(request, errors_text(exc))
            if receipt:
                messages.success(request, _("Saved. Receipt %(number)s is ready to print.") % {"number": receipt.number})
                return redirect("clinic:receipt", pk=receipt.pk)
        else:
            for error in errors:
                messages.error(request, error)
            if form.errors:
                messages.error(request, _("Please check the highlighted fields. Nothing was saved."))
    local = not visit.person.international
    rows = [{"item": i, "suggested": _list_price(i.service, visit.currency, local=local) if i.service else None,
             "value": request.POST.get(f"price_{i.pk}", "" if i.unit_price is None else i.unit_price)} for i in items]
    extra_items = [(i.name, i.unit_price) for i in visit.items.all() if i.is_extra]
    return render(request, "clinic/price.html", {
        "visit": visit, "form": form, "rows": rows, "workers": [(d, request.POST.get(f"share_{d.pk}", next(
            (s.amount for s in visit.doctor_shares.all() if s.doctor_id == d.pk), ""))) for d in workers],
        "extras": EXTRAS if with_extras else None, "posted_extras": posted_extras(request.POST) if request.method == "POST" else extra_items,
        "vm": visit_money(visit), "can_price": can_price, "nav_active": "clinic",
        "request_key": request.POST.get("request_key", "")[:60] or uuid.uuid4().hex, "check": check_,
        "method_label": _method_label(form)})


def pay_debts(request, person_pk):
    """One payment shared between the visits that still owe (K06): each visit's line is filled oldest first from the
    amount received, and can be changed; all lines are saved together or none. F1c review: the amount received is
    sent too and must be what the lines add up to; every typed line is checked (also one for a visit paid meanwhile
    by another desk); Check, then Save posts only what was checked. Dated today."""
    from apps.finance.services import visit_money

    person = person_for(request, person_pk)
    visits = []
    for v in person.visits.filter(archived_at__isnull=True).select_related("quotation_version").prefetch_related(
            "items", "payments").order_by("date", "number"):
        v.money = visit_money(v)
        if v.money["remaining"] and v.status == Visit.Status.DONE:  # K1a recheck: only finished work is owed
            v.posted = request.POST.get(f"pay_{v.pk}", "")  # a refused save shows the lines as typed
            visits.append(v)
    form, check_ = PayDebtsForm(request.POST or None), None
    if request.method == "POST":
        pks = [int(k[4:]) for k in request.POST if k.startswith("pay_") and k[4:].isdigit()]
        amounts, wrong = posted_amounts(request.POST, "pay_", pks)
        totals, wrong_totals = posted_amounts(request.POST, "total_", sorted(
            k[6:] for k in request.POST if k.startswith("total_") and len(k) == 9))
        if form.is_valid() and not wrong and not wrong_totals:
            asked = {Visit(pk=pk): amount for pk, amount in amounts.items() if amount}  # every typed line, none dropped
            saved, check_ = _checked_payment(request, person, lambda **more: services.pay_visits(
                person, asked, totals=totals, method=form.cleaned_data["method"],
                request_key=request.POST.get("request_key", "")[:40] or None, **more))
            if saved:
                messages.success(request, _("Payment saved."))
                return redirect(reverse("people:detail", args=[person.pk]) + "?tab=visits")
            if check_:
                labels = {v.pk: v.label for v in person.visits.filter(pk__in=pks)}
                check_["rows"] = [(labels.get(pk, ""), Decimal(a), c, Decimal(left) - Decimal(a))
                                  for pk, a, c, left in check_["plan"]["lines"]]
        else:
            messages.error(request, _("Please check the highlighted fields. Nothing was saved."))
    currencies = {}
    for v in visits:
        currencies.setdefault(v.amount_currency, []).append(v)
    return render(request, "clinic/pay_debts.html", {
        "person": person, "form": form, "nav_active": "patients", "check": check_, "method_label": _method_label(form),
        "currencies": [(cur, vs, request.POST.get(f"total_{cur}", "")) for cur, vs in sorted(currencies.items())],
        "request_key": request.POST.get("request_key", "")[:40] or uuid.uuid4().hex})


SAVE_PAYMENT = "save_payment"
REVIEW_SALT, REVIEW_SECONDS = "clinic.payment-review", 30 * 60
NOT_REVIEWED = {"csrfmiddlewaretoken", "review", "action", "second"}


def _checked_payment(request, person, run):
    """Klinika's payments in one press (owner, 2026-12-17): the payment is run and undone first (run(dry_run=True)),
    then posted at once with that plan, compared again under the service's locks (run(expect=plan)). Only a look-alike
    of the last 10 minutes stops at the check (F1c review): Save then posts exactly what was checked, signed with the
    page's values, the patient and the day, and needs the "second payment" box bound to these very lines. Returns
    (what was saved, or None; the check to show, or None after an error)."""
    values = {"person": person.pk, "day": timezone.localdate().isoformat(),
              "post": sorted([k, request.POST.getlist(k)] for k in request.POST if k not in NOT_REVIEWED)}
    shown = set()

    def say(exc):
        if (text := errors_text(exc)) not in shown:
            shown.add(text)
            messages.error(request, text)

    if request.POST.get("action") != SAVE_PAYMENT:
        try:
            first = run(dry_run=True)
        except ValidationError as exc:
            say(exc)
            return None, None
        if not isinstance(first, dict):  # the same press again (an answer was lost): already saved, nothing new
            return first, None
        if not first["duplicate"]:
            try:
                return run(expect=first["plan"]), None
            except ValidationError as exc:  # changed or a look-alike in between: nothing saved, the check below
                say(exc)
    else:
        try:
            reviewed = signing.loads(request.POST.get("review", ""), salt=REVIEW_SALT, max_age=REVIEW_SECONDS)
        except signing.BadSignature:
            reviewed = None
        try:
            if not reviewed or reviewed["values"] != values:
                raise ledger.Changed(_("Something changed after the check. Look at the new check and save again."))
            plan = reviewed["plan"]
            return run(expect=plan, confirm_duplicate=ledger.second_ok(request.POST.get("second"), person,
                                                                        _plan_lines(plan))), None
        except ValidationError as exc:  # Duplicate and Changed too: nothing saved, a fresh check below
            say(exc)
    try:
        check_ = run(dry_run=True)
    except ValidationError as exc:
        say(exc)
        return None, None
    check_["review"] = signing.dumps({"values": values, "plan": check_["plan"]}, salt=REVIEW_SALT)
    check_["second"] = ledger.second_token(person, _plan_lines(check_["plan"])) if check_["duplicate"] else ""
    return None, check_


def _plan_lines(plan):
    """[(visit pk, amount, currency)] of a checked plan (pay_visits' lines, or price_and_pay's one payment)."""
    return [tuple(line[:3]) for line in plan["lines"]] if "lines" in plan else [(plan["visit"], plan["paid"], plan["currency"])]


def _method_label(form):
    return dict(form.fields["method"].choices).get(form.data.get("method") if form.is_bound else None, "")


def prices(request):
    """The price list to read in lek; "Change prices" opens the editable list for everyone (owner, 2026-12-11)."""
    rate = ExchangeRate.current()
    services_qs = Service.objects.filter(active=True).select_related("category").order_by("category__order", "order", "name_en")
    rows = [{"category": s.category, "name": s.tr("name", "sq"), "unit": s.get_unit_display(), "lek": s.lek_price(rate.all_per_eur if rate else None),
             "converted": s.price_lek is None, "eur": s.price} for s in services_qs]
    return render(request, "clinic/prices.html", {"rows": rows, "rate": rate, "nav_active": "clinic"})


def _posted_rows(post):
    """After a refused save the rows come back exactly as typed."""
    return [{"service": s, "name": n, "teeth": t, "qty": q, "price": p, "doctor": d, "note": o}
            for s, n, t, q, p, d, o in posted(post)]


def _qr(url):
    """The QR as an image (data URI): works the same in the browser, on the Xprinter and in the PDF."""
    return segno.make(url, error="m").svg_data_uri(scale=4, border=1)


def receipt_lines(visit):
    """The receipt's lines: each treatment with its price, or, with one agreed total for the visit, the treatments on
    one line at that total; the other costs (taxi, hotel…) after them."""
    items = list(visit.items.all())
    if visit.agreed_total is None:
        return items
    from types import SimpleNamespace

    from apps.quotations import totals as calc

    treatments = [i for i in items if not i.is_extra]
    agreed = calc.rnd(visit.agreed_total, visit.currency)
    one = SimpleNamespace(name=" + ".join(i.name for i in treatments), quantity=1, unit_price=agreed, amount=agreed,
                          teeth=sorted({t for i in treatments for t in i.teeth}))
    return [one, *(i for i in items if i.is_extra)]


def invoice_language(request):
    requested = request.GET.get("lang")
    return requested if requested in ("sq", "it", "en") else PRINT_LANGUAGE


def receipt_context(request, receipt, language=PRINT_LANGUAGE):
    visit = receipt.visit
    clinic = ClinicSettings.get()
    paid = services.paid_for(visit)
    url = request.build_absolute_uri(reverse("clinic:public_receipt", args=[receipt.token]))
    if language != PRINT_LANGUAGE:
        url += f"?lang={language}"
    return {"receipt": receipt, "visit": visit, "person": visit.person, "items": receipt_lines(visit),
            "clinic": clinic, "currency": visit.currency, "total": visit.total, "paid": paid,
            "remaining": visit.total - paid, "qr": _qr(url), "public_url": url, "pdf_lang": language,
            "next": services.next_appointment(visit.person, receipt.created_at)}


def _receipt(request, pk):
    receipt = get_object_or_404(Receipt.objects.select_related("visit__person", "visit__doctor"), pk=pk)
    check(request, receipt.visit.person)
    return receipt


def receipt(request, pk):
    """After saving: print the 80mm receipt or the A4 invoice, add the NIVF, switch the QR link off."""
    receipt = _receipt(request, pk)
    form = ReceiptForm(request.POST or None, instance=receipt)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, _("Saved."))
        return redirect("clinic:receipt", pk=receipt.pk)
    return render(request, "clinic/receipt.html", {**receipt_context(request, receipt), "form": form, "nav_active": "clinic"})


def thermal_logo(clinic, width=290):
    """The clinic logo for the black-only thermal printer: every pixel that stands out from the logo's background
    becomes black, the rest white (so white-on-pink prints as a black logo), cropped to the logo and made 290 px wide (about 36mm at the printer's 203 dpi; owner 2026-12-11: smaller).
    "" without a logo or when it cannot be read: the receipt then shows the clinic name only."""
    import base64
    import io

    from PIL import Image, ImageChops

    if not clinic.logo:
        return ""
    try:
        with clinic.logo.open("rb") as f:
            image = Image.open(io.BytesIO(f.read()))
            image.load()
    except Exception:  # an unreadable logo never stops a receipt
        return ""
    if image.mode in ("RGBA", "LA", "P"):
        image = image.convert("RGBA")
        flat = Image.new("RGBA", image.size, "white")
        flat.alpha_composite(image)
        image = flat
    gray = image.convert("L")
    w, h = gray.size
    border = [gray.getpixel((x, y)) for x in range(0, w, max(w // 20, 1)) for y in (0, h - 1)]
    background = sorted(border)[len(border) // 2]
    mark = ImageChops.difference(gray, Image.new("L", gray.size, background)).point(lambda v: 255 if v > 40 else 0)
    box = mark.getbbox()
    if not box:
        return ""
    mark = mark.crop(box)
    mark = mark.resize((width, max(round(mark.height * width / mark.width), 1)), Image.LANCZOS)
    out = io.BytesIO()
    Image.eval(mark, lambda v: 255 - v).convert("1", dither=Image.NONE).save(out, "PNG")
    return "data:image/png;base64," + base64.b64encode(out.getvalue()).decode()


@xframe_options_sameorigin
def receipt_80mm(request, pk):
    """The receipt for the 80mm Xprinter: Chrome prints this page (driver paper 80mm, margins None).
    The receipt page prints it from a hidden frame, so only this page may be framed, and only by the CRM itself."""
    receipt = _receipt(request, pk)
    context = receipt_context(request, receipt)
    context["logo"] = thermal_logo(context["clinic"])
    with translation.override(PRINT_LANGUAGE):
        response = render(request, "clinic/receipt_80mm.html", context)
    response["Content-Security-Policy"] = CSP.format(frames="'self'")
    return response


def invoice_pdf(request, pk):
    receipt = _receipt(request, pk)
    context = receipt_context(request, receipt, invoice_language(request))
    context["logo"] = _logo_data_uri(context["clinic"])
    with translation.override(context["pdf_lang"]):
        html = render(request, "clinic/invoice_pdf.html", context).content.decode()
    response = HttpResponse(HTML(string=html).write_pdf(), content_type="application/pdf")
    disposition = "attachment" if request.GET.get("download") else "inline"
    response["Content-Disposition"] = f'{disposition}; filename="Fatura-{receipt.number}.pdf"'
    response["Cache-Control"] = "private, no-store"
    return response


@login_not_required
def public_receipt(request, token):
    """What the QR opens, without a login: the full receipt (owner's choice, 2026-12-09), never indexed."""
    receipt = get_object_or_404(Receipt.objects.select_related("visit__person", "visit__doctor"), token=token, public=True)
    context = receipt_context(request, receipt, invoice_language(request))
    context["logo"] = _logo_data_uri(context["clinic"])
    with translation.override(context["pdf_lang"]):
        response = render(request, "clinic/public_receipt.html", context)
    response["X-Robots-Tag"] = "noindex, nofollow"
    response["Cache-Control"] = "private, no-store"
    response["Referrer-Policy"] = "no-referrer"
    return response


DoctorFormSet = modelformset_factory(Doctor, form=DoctorForm, formset=BaseDoctorFormSet, extra=2, can_delete=False)


@staff_member_required
def doctors(request):
    """Settings → Doctors: the names staff pick in Klinika. A doctor who left is switched off, never deleted."""
    formset = DoctorFormSet(request.POST or None, queryset=Doctor.objects.all())
    if request.method == "POST" and formset.is_valid():
        formset.save()
        messages.success(request, _("Doctors saved."))
        return redirect("clinic:doctors")
    return render(request, "clinic/doctors.html", {"formset": formset, "nav_active": "settings"})


@staff_member_required
def chairs(request):
    """Settings → Chairs (K1b): the clinic's chairs or rooms; two planned appointments never share one at a time. A
    chair no longer used is switched off, never deleted."""
    from .models import Chair

    formset = modelformset_factory(Chair, fields=["name", "active", "order"], extra=2, can_delete=False)(
        request.POST or None, queryset=Chair.objects.all())
    if request.method == "POST" and formset.is_valid():
        formset.save()
        messages.success(request, _("Saved."))
        return redirect("clinic:chairs")
    return render(request, "clinic/chairs.html", {"formset": formset, "nav_active": "settings"})


@require_POST
def scan_order_new(request, visit_pk):
    """L2: Visits tab → Order a scan: a code for the lab to write on the delivery (any role that can open the patient)."""
    from . import scans

    visit = get_object_or_404(Visit, pk=visit_pk)
    check(request, visit.person)
    try:
        order = scans.new_order(visit, user=request.user)
    except ValidationError as exc:
        messages.error(request, errors_text(exc))
    else:
        messages.success(request, _("Scan order %(code)s: give this code to the lab with the request.") % {"code": order})
    return redirect(reverse("people:detail", args=[visit.person_id]) + "?tab=visits")


def scan_open(request, pk):
    """L2: open a new scan from Klinika: the order's doctor's notice is gone, the chart opens on Documents."""
    from . import scans
    from .models import ScanIntake

    intake = get_object_or_404(ScanIntake.objects.select_related("order__person", "order__doctor"), pk=pk,
                               status=ScanIntake.Status.FILED)
    check(request, intake.order.person)
    scans.mark_seen(intake, request.user)
    return redirect(reverse("people:detail", args=[intake.order.person_id]) + "?tab=documents")


def _scans_for(request):
    """(waiting, filed, open orders) this user may see: Owner-only patients stay the Owner's (people.access), also a
    held scan whose reason names one of their order codes."""
    from .models import ScanIntake, ScanOrder

    from . import scans

    orders = visible_people(request, ScanOrder.objects.select_related("person", "visit", "doctor"), "person__")
    hidden = scans.hidden_codes(request)
    waiting = [i for i in ScanIntake.objects.filter(status=ScanIntake.Status.REVIEW).select_related("order")
               if not scans.is_hidden(i, hidden)]
    filed = visible_people(request, ScanIntake.objects.filter(status=ScanIntake.Status.FILED)
                           .select_related("order__person"), "order__person__")
    return waiting, filed, orders.filter(status=ScanOrder.Status.OPEN)


@admin_only
def scans_page(request):
    """Klinika → Lab scans (L2, Admin/Owner): scans waiting with their reason (Try again, Link to an order, Set aside),
    the ones filed (Undo the link), and the orders still open (Cancel)."""
    from . import scans
    from .models import ScanIntake, ScanOrder

    from apps.people.access import can_see

    waiting, filed, orders = _scans_for(request)
    sees = lambda person: can_see(request.user, person)  # noqa: E731
    if request.method == "POST":
        action = request.POST.get("action", "")
        try:
            if action == "cancel":
                scans.cancel_order(get_object_or_404(orders, pk=request.POST.get("order") or 0))
            else:
                pk = int(request.POST.get("intake") or 0) if str(request.POST.get("intake", "")).isdigit() else 0
                intake = next((i for i in waiting if i.pk == pk), None) or get_object_or_404(filed, pk=pk)
                if action == "retry":
                    intake = scans.retry(intake, request.user, sees)
                elif action == "link":
                    intake = scans.link(intake, request.POST.get("code", ""), request.user, sees)
                elif action == "unlink":
                    scans.unlink(intake, request.user, sees)
                elif action == "dismiss":
                    scans.dismiss(intake, request.user)
                if action in ("retry", "link"):
                    if intake.status == ScanIntake.Status.FILED:
                        messages.success(request, _("Scan filed on %(code)s.") % {"code": intake.order})
                    else:
                        messages.warning(request, intake.reason_text)
        except ValidationError as exc:
            messages.error(request, errors_text(exc))
        return redirect("clinic:scans")
    return render(request, "clinic/scans.html", {"waiting": waiting, "filed": filed[:50], "orders": orders,
                                                 "nav_active": "clinic"})


@owner_required
def lab_settings(request):
    """Settings → Lab mailbox (Owner only, 1.5): the mailbox the lab writes to, and the last e-mails filed."""
    box = LabMailbox.get()
    form = LabMailboxForm(request.POST or None, instance=box)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, _("Saved."))
        return redirect("clinic:lab")
    return render(request, "clinic/lab.html", {"form": form, "box": box, "nav_active": "settings",
                                               "recent": LabMessage.objects.select_related("person")[:30]})


@owner_required
def whatsapp_settings(request):
    """Settings → WhatsApp (Owner only): the clinic's WhatsApp Business number and its templates for the automatic
    messages (switched on in Settings → Messages), a test message, and the reminders sent before N1."""
    from apps.marketing.meta import MetaError

    from .whatsapp import send_template

    config = WhatsAppSettings.get()
    form = WhatsAppForm(request.POST if request.POST.get("action") == "save" else None, instance=config)
    if request.method == "POST":
        if request.POST.get("action") == "save" and form.is_valid():
            form.save()
            messages.success(request, _("Saved."))
            return redirect("clinic:whatsapp")
        if request.POST.get("action") == "test":
            from apps.people.services import normalize_phone

            phone = normalize_phone(request.POST.get("phone", ""))
            if not phone or not config.phone_number_id or not config.token_encrypted:
                messages.error(request, _("Fill in the phone number ID, the access token and a phone number first."))
            else:
                try:
                    send_template(config, phone, config.checkup_template, [_("Test"), ClinicSettings.get().name], "sq")
                except MetaError as exc:
                    messages.error(request, _("WhatsApp did not send it: %(error)s") % {"error": exc})
                else:
                    messages.success(request, _("Sent: the message should arrive on %(phone)s in a few seconds.") % {"phone": phone})
            return redirect("clinic:whatsapp")
    return render(request, "clinic/whatsapp.html", {
        "form": form, "config": config, "nav_active": "settings",
        "recent": WhatsAppMessage.objects.select_related("follow_up__person")[:20],
    })


# ---------- N1: automatic messages ----------

def visible_replies(request):
    allowed = visible_people(request, Message.objects.all(), "person__")
    scope = Q(original__in=allowed)
    if request.user.is_superuser:
        scope |= Q(original__isnull=True)
    return WhatsAppReply.objects.filter(scope)


def reply_list(request):
    from django.core.paginator import Paginator
    from django.db.models import Exists, OuterRef
    from apps.core import secrets as crypto

    from .messaging import shared

    history = request.GET.get("show") == "reviewed"
    replies = visible_replies(request)
    other = replies.filter(original__appointment_id=OuterRef("original__appointment_id"),
                           original__person_id=OuterRef("original__person_id"),
                           original__expires_at=OuterRef("original__expires_at"),
                           intent__in=["confirm", "reschedule"]).exclude(intent=OuterRef("intent"))
    rows = (replies.filter(reviewed_at__isnull=not history)
            .select_related("original__person", "original__appointment__visit", "reviewed_by")
            .annotate(conflicting=Exists(other)).order_by("-received_at", "-pk"))
    page = Paginator(rows, 30).get_page(request.GET.get("page"))
    now = timezone.now()
    for row in page:
        msg = row.original
        if not msg:
            if request.user.is_superuser:
                row.sender = crypto.decrypt(row.sender_encrypted)
            continue
        a = msg.appointment
        row.shared = shared(msg.to, msg.person)
        row.stale = (not a or a.status != a.Status.PLANNED or a.starts_at != msg.expires_at
                     or a.starts_at <= now or a.visit.is_archived or a.visit.person_id != msg.person_id
                     or msg.person.is_archived)
    return render(request, "clinic/replies.html", {"page": page, "history": history, "nav_active": "clinic"})


@require_POST
def review_reply(request, pk):
    reply = get_object_or_404(visible_replies(request), pk=pk)
    with transaction.atomic():
        reply = WhatsAppReply.objects.select_for_update().get(pk=reply.pk)
        if reply.reviewed_at is None:
            reply.reviewed_at, reply.reviewed_by, reply.sender_encrypted = timezone.now(), request.user, ""
            reply.save(update_fields=["reviewed_at", "reviewed_by", "sender_encrypted"])
    return redirect("clinic:replies")


def messages_page(request):
    """Klinika → Messages: what the CRM sends by itself, for review. Waiting, sent, problems (failed or result
    unknown) and cancelled with the reason and every try; only patients this login may see."""
    from . import messaging

    shown = visible_people(request, Message.objects.all(), "person__")
    counts, groups = messaging.overview(shown)
    show = request.GET.get("show") if request.GET.get("show") in groups else ("problems" if counts["problems"] else "upcoming")
    rows = (shown.filter(status__in=groups[show]).select_related("person", "appointment")
            .prefetch_related("attempts").order_by("-due_at" if show in ("sent", "cancelled") else "due_at")[:200])
    config = MessagingSettings.get()
    return render(request, "clinic/messages.html", {
        "rows": rows, "counts": counts, "show": show, "config": config, "live": settings.MESSAGES_LIVE,
        "nav_active": "clinic"})


@require_POST
def message_action(request, pk):
    """Try again (failed, or unknown and checked it did not arrive), It arrived (unknown), or Cancel (waiting)."""
    from . import messaging

    message = get_object_or_404(visible_people(request, Message.objects.all(), "person__"), pk=pk)
    action = {"retry": messaging.try_again, "arrived": messaging.mark_arrived, "cancel": messaging.cancel_by_staff}.get(
        request.POST.get("action"))
    if action and action(message):
        messages.success(request, _("Saved."))
    else:
        messages.error(request, _("This message changed meanwhile: nothing was done."))
    return redirect(f"{reverse('clinic:messages')}?show={request.POST.get('show', '')}")


@owner_required
def messaging_settings(request):
    """Settings → Messages (Owner): what is sent by itself, on which channels, at which hours, with which retries."""
    config = MessagingSettings.get()
    form = MessagingForm(request.POST or None, instance=config)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, _("Saved."))
        return redirect("clinic:messaging")
    return render(request, "clinic/messaging.html", {"form": form, "config": config, "live": settings.MESSAGES_LIVE,
                                                     "clinic": ClinicSettings.get(), "nav_active": "settings"})
