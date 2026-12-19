import uuid
from datetime import date, timedelta

from django.contrib import messages
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Case, F, IntegerField, Min, Q, Value, When
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy
from django.views.decorators.http import require_GET, require_POST

from apps.accounts import privileges
from apps.backups.views import owner_required
from apps.core import live
from apps.core.http import open_stored
from apps.core.models import ClinicSettings, Tag

from . import services
from .forms import ConvertLeadForm, LeadForm, NoteForm, PersonForm
from .models import FollowUp, Lead, LeadSource, Note, PatientProfile, Person
from .access import admin_only, check, is_admin, person_for, visible_people

PAGE_SIZE = 25
PATIENT_SORTS = {"name": ("last_name", "first_name"), "-created": ("-created_at",), "created": ("created_at",),
                 "journey": ("journey_order", "last_name"), "-journey": ("-journey_order", "last_name"),
                 "visit": (F("next_visit").asc(nulls_last=True), "last_name"),
                 "-visit": (F("next_visit").desc(nulls_last=True), "last_name")}
MONEY_SORTS = ("balance", "-balance")  # worked out per patient, so sorted after reading
LEAD_SORTS = {"-received": ("-received_at",), "received": ("received_at",), "name": ("person__last_name", "person__first_name")}


def _search(qs, q, prefix=""):
    if not q:
        return qs
    phone_digits = "".join(ch for ch in q if ch.isdigit())
    cond = Q()
    for word in q.split():
        cond &= (Q(**{f"{prefix}first_name__icontains": word}) | Q(**{f"{prefix}last_name__icontains": word})
                 | Q(**{f"{prefix}social_handle__icontains": word}) | Q(**{f"{prefix}email__icontains": word}))
    if len(phone_digits) >= 4:
        cond |= Q(**{f"{prefix}phone__contains": phone_digits}) | Q(**{f"{prefix}phone_alt__contains": phone_digits})
    return qs.filter(cond)


def _page(request, qs):
    params = request.GET.copy()
    params.pop("page", None)
    return Paginator(qs, PAGE_SIZE).get_page(request.GET.get("page")), params.urlencode()


SHOWS = ("owes", "awaiting", "planned")  # Patients: who still has to pay, visits waiting for a price, a visit planned


def patient_list(request):
    """Patients with where they stand: next visit and still to pay, per currency as on their file (ledger.owing).
    Quick filters (owner, 2026-12-17): not paid, awaiting a price, with a visit planned. Every column heading sorts."""
    from apps.core.models import ExchangeRate
    from apps.finance.ledger import owing
    from apps.visits.models import Visit
    from apps.visits.services import OPEN

    journeys = [value for value, _label in PatientProfile.Journey.choices]
    qs = (Person.objects.filter(patient__isnull=False, patient__archived_at__isnull=True)
          .select_related("patient").prefetch_related("tags")
          .annotate(next_visit=Min("visits__date", filter=Q(visits__status__in=OPEN, visits__archived_at__isnull=True)),
                    journey_order=Case(*[When(patient__journey_stage=v, then=Value(i)) for i, v in enumerate(journeys)],
                                       default=Value(len(journeys)), output_field=IntegerField())))
    q = request.GET.get("q", "").strip()
    tag = request.GET.get("tag", "")
    show = request.GET.get("show", "") if request.GET.get("show") in SHOWS else ""
    sort = request.GET.get("sort", "name")
    if sort not in PATIENT_SORTS and sort not in MONEY_SORTS:
        sort = "name"
    qs = visible_people(request, _search(qs, q))
    if tag.isdigit():
        qs = qs.filter(tags__id=int(tag))
    from apps.clinic.models import doctor_of

    my_doctor = doctor_of(request.user)
    if my_doctor and request.GET.get("mine"):
        qs = qs.filter(visits__doctor=my_doctor)
    debts = owing(list(qs.values_list("pk", flat=True)))
    counts = {"owes": qs.filter(pk__in=list(debts)).distinct().count(),
              "awaiting": qs.filter(visits__pricing=Visit.Pricing.AWAITING, visits__archived_at__isnull=True).distinct().count(),
              "planned": qs.filter(next_visit__isnull=False).count()}
    if show == "owes":
        qs = qs.filter(pk__in=list(debts))
    elif show == "awaiting":
        qs = qs.filter(visits__pricing=Visit.Pricing.AWAITING, visits__archived_at__isnull=True)
    elif show == "planned":
        qs = qs.filter(next_visit__isnull=False)
    qs = qs.order_by(*PATIENT_SORTS.get(sort, PATIENT_SORTS["name"])).distinct()
    if sort in MONEY_SORTS:  # what they owe, lek counted at today's rate only to put the list in order
        rate = ExchangeRate.current()
        lek = rate.all_per_eur if rate else 100

        def owed(person):
            per = debts.get(person.pk, {})
            return sum((amount if cur != "ALL" else amount / lek for cur, amount in per.items()), 0)
        qs = sorted(qs, key=owed, reverse=sort == "-balance")
    page, query_string = _page(request, qs)
    visits = {}
    for v in Visit.objects.filter(person__in=list(page), status__in=OPEN).order_by("date", "number"):
        visits.setdefault(v.person_id, v)  # the first open visit: dated ones first, then projected without a date
    for person in page:
        person.next_open_visit = visits.get(person.pk)
        person.owes = sorted(debts.get(person.pk, {}).items())
    return render(request, "people/patient_list.html", {
        "page": page, "query_string": query_string, "tags": Tag.objects.all(), "counts": counts,
        "filters": {"q": q, "tag": tag, "sort": sort, "mine": request.GET.get("mine"), "show": show}, "my_doctor": my_doctor,
        "columns": [("visit", _("Next visit")), ("balance", _("Still to pay"))],
    })


def archived_people(request):
    """Everyone archived (patients and leads), newest first, to open or bring back."""
    people = visible_people(request, Person.all_objects.filter(archived_at__isnull=False)).select_related("patient").order_by("-archived_at")
    q = request.GET.get("q", "").strip()
    if q:
        people = _search(people, q)
    return render(request, "people/archived.html", {"people": people[:200], "q": q, "nav_active": "patients"})


@admin_only
def lead_excel(request):
    """Every lead as an Excel file, for calling them one by one: the Owner's, or an administrator holding "export" (ID9;
    leads are never Staff's). Owner-only people stay out for anyone but the Owner."""

    from apps.marketing import lead_excel

    privileges.require(request.user, "export")
    if not (request.GET.get("download") or request.GET.get("count")):  # the choices live in Settings → Data and exports
        return redirect(f"{reverse('core:data')}#leads")
    which = [w for w in request.GET.getlist("which") if w in dict(lead_excel.WHICH)] or ["all"]

    def day(name):
        try:
            return date.fromisoformat(request.GET.get(name, ""))
        except ValueError:
            return None

    filters = dict(start=day("from"), end=day("to"), source=request.GET.getlist("source"), group=request.GET.getlist("group"),
                   nationality=request.GET.getlist("nationality"), not_exported=bool(request.GET.get("not_exported")),
                   sort=request.GET.get("sort", "newest"), people=request.GET.get("people", "").split(","),
                   preventiv=request.GET.getlist("preventiv"), exported=request.GET.getlist("exported"),
                   owner=request.user.is_superuser)
    if request.GET.get("count"):  # the live count on the export page; nothing is marked as exported
        from django.http import JsonResponse

        leads = lead_excel.filtered(which, **filters)
        return JsonResponse({"leads": len(leads), "people": len({lead.person_id for lead in leads})})
    data, _count = lead_excel.workbook(which, columns=set(request.GET.getlist("col")),
                                       questions=set(request.GET.getlist("q")), **filters)
    response = FileResponse(data, as_attachment=True, filename=f"leads-{timezone.localdate():%Y-%m-%d}.xlsx",
                            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    response["Cache-Control"] = "private, no-store"
    return response


@admin_only
def lead_list(request):
    q = request.GET.get("q", "").strip()
    status = request.GET.get("status", "new")
    owner = request.user.is_superuser
    if status == "older" and not owner:
        status = "new"
    base = Lead.with_older if owner and status in ("older", "all") else Lead.objects  # Older: the Owner's only
    qs = base.select_related("person", "source").prefetch_related("person__tags")
    source = request.GET.get("source", "")
    sort = request.GET.get("sort", "-received")
    qs = _search(qs, q, prefix="person__")
    if status == "old":  # leads from before the CRM, imported later: their own list
        qs = qs.filter(is_old=True)
    elif status == "older":
        qs = qs.filter(is_older=True)
    elif status != "all":
        qs = qs.filter(is_old=False)
    if status == "open":
        qs = qs.filter(converted_at__isnull=True).exclude(stage=Lead.Stage.LOST)
    elif status == "new":  # the same leads as Today's "New leads to contact"
        qs = qs.filter(converted_at__isnull=True, stage=Lead.Stage.NEW, person__last_contacted_at__isnull=True)
    elif status == "contacted":
        qs = qs.filter(converted_at__isnull=True, person__last_contacted_at__isnull=False).exclude(stage=Lead.Stage.LOST)
    elif status == "converted":
        qs = qs.filter(converted_at__isnull=False)
    elif status == "lost":
        qs = qs.filter(stage=Lead.Stage.LOST)
    if source.isdigit():
        qs = qs.filter(source_id=int(source))
    tag = request.GET.get("tag", "")
    if tag.isdigit():
        qs = qs.filter(person__tags__id=int(tag))
    campaign = request.GET.get("campaign", "")
    campaigns, form_names = services.campaign_choices(qs)
    if campaign:
        qs = qs.filter(**services.campaign_filter(campaign))
    qs = qs.order_by(*LEAD_SORTS.get(sort, LEAD_SORTS["-received"]))
    page, query_string = _page(request, qs)
    for lead in page:
        lead.campaign_label = lead.campaign_name or (form_names.get(lead.form_id) and _("Form: %(name)s") % {"name": form_names[lead.form_id]}) or ""
    return render(request, "people/lead_list.html", {
        "page": page, "query_string": query_string, "sources": LeadSource.objects.all(), "campaigns": campaigns,
        "tags": Tag.objects.all(), "filters": {"q": q, "status": status, "source": source, "sort": sort, "campaign": campaign, "tag": tag},
    })


def patient_create(request):
    form = PersonForm(request.POST or None, request.FILES or None, user=request.user)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            person = form.save()
            services.make_patient(person)
        messages.success(request, _("Patient created."))
        return redirect("people:detail", pk=person.pk)
    return render(request, "people/person_form.html", {"form": form, "title": _("New patient")})


@admin_only
def lead_create(request):
    form = LeadForm(request.POST or None, user=request.user)
    if request.method == "POST" and form.is_valid():
        lead = form.save()
        messages.success(request, _("Lead saved."))
        return redirect("people:detail", pk=lead.person_id)
    return render(request, "people/lead_form.html", {"form": form})


TABS = [
    # Six tabs, nothing repeated (decided with the clinic 2026-10-25). Notes live in the notes panel; appointments
    # will live inside visits; payments, costs and financing share Money; lead/campaign and history are in Details.
    ("overview", gettext_lazy("Overview"), ""),
    ("preventivs", gettext_lazy("Preventivi"), ""),
    ("visits", gettext_lazy("Visits"), ""),
    ("money", gettext_lazy("Money"), ""),
    ("documents", gettext_lazy("Documents"), ""),
    ("details", gettext_lazy("Details"), ""),
]
HIDDEN_TABS = {"history"}  # reached from Details, not shown in the tab bar
OLD_TABS = {"notes": "overview", "lead": "details", "expenses": "money", "payments": "money", "travel": "money",
            "appointments": "visits"}  # old links keep working


def tooth_history(visits):
    """[(tooth, [visit items on it, oldest first])] by tooth number: the tooth chart over time (dental record)."""
    teeth = {}
    for visit in sorted(visits, key=lambda v: (v.date is None, v.date or 0, v.pk)):
        for item in visit.items.all():
            for tooth in item.teeth or []:
                teeth.setdefault(str(tooth), []).append({"visit": visit, "name": item.name})
    return sorted(teeth.items(), key=lambda kv: (not kv[0].isdigit(), int(kv[0]) if kv[0].isdigit() else 0, kv[0]))


def person_detail(request, pk):
    person = person_for(request, pk, Person.all_objects.select_related("patient").prefetch_related("tags"))
    from apps.core import modules

    quotes_on = modules.on("preventiva")  # P2c: without Preventiva the file has five tabs; the preventivi are kept
    tabs = [t for t in TABS if quotes_on or t[0] != "preventivs"]
    tab = request.GET.get("tab", "overview")
    tab = OLD_TABS.get(tab, tab)
    if tab not in {key for key, _label, _step in tabs} | HIDDEN_TABS:
        tab = "overview"
    leads = (Lead.all_objects if request.user.is_superuser else Lead.all_objects.filter(is_older=False)).filter(
        person=person).select_related("source")
    notes = Note.objects.filter(person=person)
    context = {
        "person": person,
        "nav_active": "patients" if person.is_patient else "leads",
        "tab": tab,
        "tabs": tabs,
        "leads": leads,
        "open_lead": next((lead for lead in leads if not lead.converted_at and not lead.is_archived), None),
        "notes_count": notes.count(),
        "note_form": NoteForm(),
        "all_tags": Tag.objects.filter(key=None).exclude(pk__in=person.tags.all()),
    }
    # Notes panel: the box to write a note, and the pinned notes. Every note is in the timeline (Pin / Edit there).
    context["pinned_notes"] = notes.filter(pinned=True)
    context["current_lead"] = services.open_lead(person)
    context["open_follow_ups"] = FollowUp.objects.filter(person=person, status=FollowUp.Status.OPEN)
    today = timezone.localdate()  # one-tap follow-ups when none is planned (owner, 2026-12-17)
    context.update(in_week=today + timedelta(days=7), in_month=today + timedelta(days=30), in_three_months=today + timedelta(days=91))
    context["stale_days"] = ClinicSettings.get().lead_stale_days
    context["stages"] = Lead.Stage.choices
    travel = {"converted", "travel_booked", "arrived"}  # stages of patients who fly in: not offered for local ones
    context["journeys"] = [(value, label) for value, label in PatientProfile.Journey.choices
                           if person.international or value not in travel
                           or value == getattr(getattr(person, "patient", None), "journey_stage", None)]
    if tab == "preventivs":
        quotations = list(person.quotations.prefetch_related("versions"))
        for q in quotations:
            versions = sorted(q.versions.all(), key=lambda v: -v.version_no)
            q.current_version, q.older_versions = versions[0], versions[1:]
        context["quotations"] = quotations
        from apps.quotations.models import Quotation

        context["archived_quotations"] = Quotation.all_objects.filter(person=person, archived_at__isnull=False)
    from apps.visits import services as visit_services

    context["summary_next_visit"] = person.visits.filter(status__in=visit_services.OPEN).first()
    last_quote = person.quotations.prefetch_related("versions").first() if quotes_on else None
    context["summary_quote"] = max(last_quote.versions.all(), key=lambda v: v.version_no) if last_quote else None
    if person.is_patient or tab in ("visits", "money"):
        from datetime import date as _date

        from apps.finance.services import visit_money, visits_summary

        visits = list(person.visits.select_related("doctor", "quotation_version", "receipt")
                      .prefetch_related("items__doctor", "payments", "scan_orders"))
        # newest first, planned ones on top; a finished visit with no date (an opening balance) is the oldest
        visits.sort(key=lambda v: (v.date or (_date.min if v.status == v.Status.DONE else _date.max), v.number),
                    reverse=True)
        for v in visits:
            v.money = visit_money(v)
        context["visit_summary"] = visits_summary(visits)  # the header's "still to pay": each currency apart
        from apps.finance import ledger

        context["credit"] = ledger.credit(person)  # F1a: unused money per currency, until "Use credit"
        display = ClinicSettings.get().display_currency
        rows = ledger.balances(person)
        context["approx"] = {"currency": display, "total": ledger.approx_total(rows, display)} if rows else None
        # F1b (G3): the header and the Money tab read the same per-currency balances as the visits, never euros
        context["balances"] = sorted(rows.items())
        context["owes"] = any(r["remaining"] for r in rows.values())
    if tab == "visits":
        context["visits"] = visits
        context["tooth_history"] = tooth_history(context["visits"])
        from apps.visits.models import OrthoNote

        context["ortho_chart"] = (OrthoNote.objects.filter(visit__in=visits).select_related("visit__doctor")
                                  .order_by("-visit__date", "-visit__pk"))
        from apps.visits.services import treatment_plan

        context["plan"] = treatment_plan(person)
        from apps.visits.services import plan_progress

        context["phase_plans"] = [plan_progress(p, visits) for p in person.treatment_plans.prefetch_related("phases")]
        context["plan_key"] = uuid.uuid4().hex
        context["unlinked_visits"] = [v for v in visits if not v.phase_id]
        from apps.clinic.models import LabMailbox

        box = LabMailbox.get()  # "Order a scan" only for a clinic whose lab writes codes (a prefix set up)
        context["scans_on"] = box.scans_ready and bool(box.scan_prefix.strip())
    if tab in ("money", "overview"):
        from apps.finance.services import summary

        context["expense_summary"] = summary(person)
    if tab == "money":
        from apps.finance.services import money

        context["expenses"] = person.expenses.select_related("visit")
        context["money"] = money(person)
        from apps.finance.models import Payment

        context["payment_methods"] = Payment.Method.choices
        context["lead_cost"] = None  # P2f: the lead cost is on Campaigns only, never on the Money tab (owner, 2026-12-13)
    if tab in ("overview", "money"):
        from apps.marketing.services import lead_origin

        context["lead_origin"] = lead_origin(person)

    if tab == "documents":
        from apps.documents import services as documents
        from apps.documents.models import Document

        folder = request.GET.get("folder", "")
        folder = folder if folder in Document.Folder.values else ""
        context.update({"folders": documents.folders(person), "folder": folder,
                        "has_photos": person.documents.exclude(thumbnail="").exists()})
        if folder:
            context["folder_label"] = Document.Folder(folder).label
            if folder == Document.Folder.CONSENT:
                from apps.catalogue.models import TextBlock

                context["consent_texts"] = TextBlock.objects.filter(active=True, kind=TextBlock.Kind.CONSENT)
            context["docs"] = person.documents.filter(folder=folder)
            context["generated_docs"] = documents.generated(person).get(folder, [])
        else:
            context["recent_docs"] = person.documents.order_by("-uploaded_at")[:12]
    if tab == "overview":
        context["timeline"] = services.timeline(person, limit=30)
    if tab == "history":
        context["activity"] = services.person_activity(person, limit=200)
    return render(request, "people/person_detail.html", context)


def person_edit(request, pk):
    person = person_for(request, pk)
    form = PersonForm(request.POST or None, request.FILES or None, instance=person, require_names=person.is_patient,
                      user=request.user)
    fields = [f for f in form.fields if hasattr(person, f)]
    seen = live.form_fingerprint(Person.objects.get(pk=person.pk), fields)  # what is saved right now
    if request.method == "POST":
        if live.changed_since(request, seen):
            messages.error(request, live.conflict_message(person))
        elif form.is_valid():
            form.save()
            messages.success(request, _("Changes saved."))
            return redirect("people:detail", pk=person.pk)
    return render(request, "people/person_form.html", {"form": form, "title": _("Edit %(name)s") % {"name": person.display_name},
                                                       "person": person, "seen_version": seen})


@admin_only
def lead_convert(request, pk):
    lead = get_object_or_404((Lead.with_older if request.user.is_superuser else Lead.objects).select_related("person"), pk=pk)
    person = lead.person
    if hasattr(person, "patient"):
        messages.info(request, _("This person is already a patient."))
        return redirect("people:detail", pk=person.pk)
    guess_first, guess_last, looks_like_username = services.name_from_handle(person.social_handle)
    initial = {"first_name": person.first_name or guess_first, "last_name": person.last_name or guess_last}
    form = ConvertLeadForm(request.POST or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        services.convert_lead(lead, form.cleaned_data["first_name"], form.cleaned_data["last_name"])
        messages.success(request, _("%(name)s is now a patient.") % {"name": person.display_name})
        return redirect("people:detail", pk=person.pk)
    return render(request, "people/lead_convert.html", {
        "form": form, "lead": lead, "person": person,
        "warn_username": looks_like_username and not (person.first_name and person.last_name),
    })


@require_POST
def person_tags(request, pk):
    person = person_for(request, pk)
    if name := request.POST.get("add", "").strip():
        tag = Tag.get_or_create_by_name(name)
        if not tag.key:  # automatic tags are set by the CRM only
            person.tags.add(tag)
    if (remove := request.POST.get("remove", "")).isdigit():
        person.tags.remove(*Tag.objects.filter(pk=int(remove), key=None))
    return redirect("people:detail", pk=person.pk)


@require_POST
def remove_as_patient(request, pk):
    person = person_for(request, pk)
    try:
        services.remove_as_patient(person)
    except Exception as exc:  # ValidationError: not a patient
        messages.error(request, " ".join(getattr(exc, "messages", [str(exc)])))
    else:
        messages.success(request, _("%(name)s is a lead again.") % {"name": person.display_name})
    return redirect("people:detail", pk=person.pk)


@require_POST
def person_archive(request, pk):
    person = person_for(request, pk, Person.all_objects)
    with transaction.atomic():
        if request.POST.get("restore"):
            person.restore()
            for record in [getattr(person, "patient", None), *Lead.all_objects.filter(person=person)]:
                if record is not None:
                    record.restore()
            messages.success(request, _("Restored."))
        else:
            was_patient = person.is_patient
            for record in [getattr(person, "patient", None), *Lead.objects.filter(person=person)]:
                if record is not None:
                    record.archive()
            person.archive()
            messages.success(request, _("%(name)s archived. Nothing was deleted: Patients → Archived brings them back.")
                             % {"name": person.display_name})
            from apps.core import modules

            return redirect("people:patient_list" if was_patient or not modules.on("leads") else "people:lead_list")
    return redirect("people:detail", pk=person.pk)


@require_GET
def person_photo(request, pk):
    person = person_for(request, pk, Person.all_objects)
    if not person.photo:
        raise Http404
    response = FileResponse(open_stored(person.photo), content_type="image/jpeg")
    response["Cache-Control"] = "private, max-age=300"
    return response


@require_POST
def note_add(request, pk):
    person = person_for(request, pk)
    form = NoteForm(request.POST)
    if form.is_valid():
        note = form.save(commit=False)
        note.person = person
        note.is_sample = person.is_sample
        note.save()
        messages.success(request, _("Note saved."))
    else:
        messages.error(request, _("The note was empty, nothing saved."))
    return redirect(_back_to_file(request, person))


def note_edit(request, pk):
    note = get_object_or_404(Note.objects.select_related("person"), pk=pk)
    check(request, note.person)
    form = NoteForm(request.POST or None, instance=note)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, _("Note saved."))
        return redirect(f"{reverse('people:detail', args=[note.person_id])}?tab=overview#timeline")
    return render(request, "people/note_form.html", {"form": form, "note": note})


@require_POST
def note_pin(request, pk):
    note = get_object_or_404(Note, pk=pk)
    check(request, note.person)
    note.pinned = not note.pinned
    note.save()
    return redirect(_back_to_file(request, note.person))


@require_POST
def note_archive(request, pk):
    note = get_object_or_404(Note, pk=pk)
    check(request, note.person)
    note.archive()
    messages.success(request, _("Note archived. It stays in the history."))
    return redirect(_back_to_file(request, note.person))


def _back_to_file(request, person):
    """A new or pinned note shows in the timeline (Overview); from another tab, stay on that tab."""
    tab = request.POST.get("tab", "overview")
    return f"{reverse('people:detail', args=[person.pk])}?tab={tab}#{'timeline' if tab == 'overview' else 'notes'}"


@owner_required
def patient_import(request):
    """Settings → Data → Import patients: check an Excel/CSV list, then import the rows without problems."""
    from . import importer

    rows, result, plan = None, None, None
    if request.method == "POST" and request.FILES.get("file"):
        upload = request.FILES["file"]
        if not upload.name.lower().endswith((".xlsx", ".csv")):
            messages.error(request, _("Choose an Excel (.xlsx) or CSV file."))
        else:
            try:
                rows = importer.read(upload)
            except Exception:  # a damaged or wrong file: say so instead of an error page
                messages.error(request, _("This file could not be read. Save it again as .xlsx or .csv."))
            else:
                plan = importer.plan(rows)  # before Import: what it is about to do
                if request.POST.get("apply"):
                    result = importer.import_rows(rows)
                    messages.success(request, _("%(created)s new patients, %(matched)s already here, %(review)s to check "
                                                "in Duplicates, %(again)s imported before.") % result)
    return render(request, "people/patient_import.html", {
        "rows": rows, "result": result, "plan": plan, "columns": importer.COLUMNS, "nav_active": "settings",
        "bad": [r for r in rows or [] if r[2]], "good": sum(1 for r in rows or [] if not r[2]),
    })


@owner_required
def patient_import_template(request):
    """4.3: the empty Excel list to fill in, column names in Albanian (or English for an English screen)."""
    from django.http import HttpResponse
    from django.utils.translation import get_language

    from . import importer

    albanian = (get_language() or "").startswith("sq")
    response = HttpResponse(importer.template(albanian),
                            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    name = "pacientet-kartela.xlsx" if albanian else "patients-kartela.xlsx"
    response["Content-Disposition"] = f'attachment; filename="{name}"'
    return response


@admin_only
def duplicates(request):
    """Settings → Data → Duplicates (K1b): files that may be one person (the same phone or the same name), and rows of
    an import that wait (Owner). Nothing is joined here: "Compare and merge" opens the merge page to confirm; "Not the
    same person" stops suggesting the pair. Owner-only files stay the Owner's."""
    from collections import defaultdict

    from django.core.exceptions import ValidationError

    from . import importer
    from .models import ImportRow, NotDuplicate

    owner = request.user.is_superuser
    if request.method == "POST":
        action = request.POST.get("action", "")
        try:
            if action == "different":
                a, b = (person_for(request, int(request.POST.get(k) or 0)) for k in ("first", "second"))
                first, second = sorted((a, b), key=lambda p: p.pk)
                NotDuplicate.objects.get_or_create(first=first, second=second, defaults={"decided_by": request.user})
            elif owner and request.POST.get("choice"):
                record = get_object_or_404(ImportRow, pk=request.POST.get("row") or 0)
                choice, _sep, pk = request.POST["choice"].partition(":")
                same = person_for(request, int(pk)) if pk.isdigit() else None
                importer.resolve(record, choice, request.user, same)
        except ValidationError as exc:
            messages.error(request, " ".join(exc.messages))
        return redirect("people:duplicates")
    people = list(visible_people(request, Person.objects.filter(merged_into__isnull=True, patient__isnull=False)))
    groups = defaultdict(set)
    for p in people:
        for phone in {p.phone, p.phone_alt} - {""}:
            groups[("phone", phone)].add(p)
        groups[("name", f"{p.first_name} {p.last_name}".strip().lower())].add(p)
    decided = set(NotDuplicate.objects.values_list("first_id", "second_id"))
    pairs, seen = [], set()
    for (why, _key), members in groups.items():
        members = sorted(members, key=lambda p: p.pk)
        for i, a in enumerate(members):
            for b in members[i + 1:]:
                if (a.pk, b.pk) not in decided and (a.pk, b.pk) not in seen:
                    seen.add((a.pk, b.pk))
                    pairs.append({"a": a, "b": b, "why": why})
    rows = []
    if owner:
        for record in ImportRow.objects.filter(status=ImportRow.Status.REVIEW):
            rows.append({"row": record, "maybe": importer.candidates(importer._row(record.data))[1]})
    return render(request, "people/duplicates.html", {"pairs": pairs[:100], "rows": rows, "nav_active": "settings"})


@privileges.required("merge")  # ID9: the Owner, or who holds it
def person_merge(request, pk):
    """Join a duplicate file into this one (B7): search the other file, see both, confirm."""
    from django.core.exceptions import ValidationError

    person = person_for(request, pk)
    q = request.GET.get("q", "").strip()
    other = None
    other_pk = request.POST.get("other") or request.GET.get("other")
    if other_pk and other_pk.isdigit():
        other = person_for(request, int(other_pk), Person.objects.filter(merged_into__isnull=True))
    if request.method == "POST" and other:
        try:
            services.merge(person, other, request.user)
        except ValidationError as exc:
            messages.error(request, exc.messages[0])
        else:
            messages.success(request, _("%(other)s joined into this file.") % {"other": other.display_name})
            return redirect("people:detail", pk=person.pk)
    candidates = []
    if q and not other:
        candidates = visible_people(request, _search(Person.objects.filter(merged_into__isnull=True), q)).exclude(pk=person.pk)[:20]
    elif not other:
        candidates = visible_people(request, services.find_duplicates(person.phone, person.email, exclude_pk=person.pk)
                                    .filter(archived_at__isnull=True))[:20]
    return render(request, "people/person_merge.html", {
        "person": person, "other": other, "q": q, "candidates": candidates, "nav_active": "patients"})
