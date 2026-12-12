"""Daily work screens: Today, the lead board and global search (step A7c)."""

from datetime import timedelta

from django.db.models import Case, IntegerField, Prefetch, Q, Value, When
from django.shortcuts import render
from django.utils import timezone

from apps.core.models import ClinicSettings

from . import services
from .access import admin_only, is_admin, visible_people
from .models import FollowUp, Lead, Person

BOARD_STAGES = [s for s in Lead.Stage if s not in (Lead.Stage.LOST, Lead.Stage.RETURNING)]
COMPLETED_SHOWN_DAYS = 30


@admin_only
def today(request):
    """Who needs attention today (spec §6 daily operations; dashboard summaries come in B9)."""
    now = timezone.now()
    today_date = timezone.localdate()
    stale_days = ClinicSettings.get().lead_stale_days
    open_follow_ups = visible_people(request, FollowUp.objects.filter(status=FollowUp.Status.OPEN).select_related("person"),
                                     "person__")
    working = (Lead.objects.exclude(stage__in=[Lead.Stage.LOST, Lead.Stage.COMPLETED])
               .filter(converted_at__isnull=True, is_old=False).select_related("person", "source"))  # Old leads: their own list
    overdue = list(open_follow_ups.filter(due_on__lt=today_date))
    due_today = list(open_follow_ups.filter(due_on=today_date, time__isnull=True))  # timed ones are in the schedule
    from apps.quotations.models import QuotationVersion

    waiting = list(waiting_quotes().select_related("quotation__person").prefetch_related("options").order_by("sent_at"))
    for v in waiting:
        v.days_waiting = (today_date - timezone.localtime(v.sent_at).date()).days if v.sent_at else 0
    schedule = _schedule(today_date, today_date + timedelta(days=1))
    context = {
        "schedule_today": schedule[0],
        "schedule_tomorrow": schedule[1],
        "overdue": overdue,
        "due_today": due_today,
        "due_count": len(overdue) + len(due_today),
        "waiting_quotes": waiting,
        # Follow-ups card: overdue, today, then up to 3 days ahead (tomorrow's timed calls are in the schedule)
        "next_3_days": list(open_follow_ups.filter(due_on__gt=today_date, due_on__lte=today_date + timedelta(days=3))
                                           .exclude(due_on=today_date + timedelta(days=1), time__isnull=False).order_by("due_on", "time")),
        "new_leads": working.filter(stage=Lead.Stage.NEW, person__last_contacted_at__isnull=True).order_by("-received_at")[:10],  # newest first
        "new_leads_count": working.filter(stage=Lead.Stage.NEW, person__last_contacted_at__isnull=True).count(),
        "going_cold": working.filter(person__last_contacted_at__lt=now - timedelta(days=stale_days))
                             .exclude(person__follow_ups__status=FollowUp.Status.OPEN)
                             .order_by("person__last_contacted_at"),
        "stale_days": stale_days,
    }
    context["follow_ups_shown"] = context["due_count"] + len(context["next_3_days"])
    from apps.visits.services import for_today

    context["visits"] = for_today()
    if request.user.is_owner:  # Meta, Google and backup warnings: the Owner's to fix
        from apps.marketing.models import MetaConnection

        context["meta"] = MetaConnection.get()
        from apps.gcal.models import GoogleConnection

        context["gcal"] = GoogleConnection.get()
        from apps.backups.service import status as backup_status

        context["backup_status"] = backup_status()
    return render(request, "people/today.html", context)


@admin_only
def coming_up(request):
    """Today's Visits and Next 7 days, in full: every open visit and every planned follow-up, earliest first."""
    from apps.visits.services import for_today

    follow_ups = visible_people(request, FollowUp.objects.filter(status=FollowUp.Status.OPEN).select_related("person")
                                .order_by("due_on", "time"), "person__")
    return render(request, "people/coming_up.html", {"visits": for_today(days=None), "follow_ups": follow_ups,
                                                     "nav_active": "today"})


def waiting_quotes():
    """Sent preventivi still waiting for the patient's answer. Not waiting any more once the patient has accepted a
    preventiv (any version) or is already booking or travelling: an accepted patient is booking flights."""
    from apps.quotations.models import QuotationVersion

    from .models import PatientProfile

    J = PatientProfile.Journey
    return (QuotationVersion.objects.filter(status=QuotationVersion.Status.SENT, quotation__archived_at__isnull=True)
            .exclude(quotation__person__quotations__versions__status=QuotationVersion.Status.ACCEPTED)
            .exclude(quotation__person__patient__journey_stage__in=[J.TRAVEL_BOOKED, J.ARRIVED, J.IN_TREATMENT,
                                                                    J.SECOND_VISIT, J.COMPLETED])
            .distinct())


def _schedule(*days):
    """Calls, video calls and clinic appointments of each day, by time (each week read once)."""
    from apps.visits.services import calendar_week

    weeks = {}
    for day in days:
        monday = day - timedelta(days=day.weekday())
        if monday not in weeks:
            weeks[monday] = {d["date"]: d["items"] for d in calendar_week(monday)}
    return [weeks[day - timedelta(days=day.weekday())][day] for day in days]


@admin_only
def lead_board(request):
    stale_days = ClinicSettings.get().lead_stale_days
    open_fu = Prefetch("person__follow_ups", queryset=FollowUp.objects.filter(status=FollowUp.Status.OPEN), to_attr="open_fu")
    leads = (Lead.objects.filter(is_old=False).exclude(stage__in=[Lead.Stage.LOST, Lead.Stage.RETURNING])
             .exclude(stage=Lead.Stage.COMPLETED, received_at__lt=timezone.now() - timedelta(days=COMPLETED_SHOWN_DAYS))
             .select_related("person", "source").prefetch_related(open_fu, "person__tags")
             # in every column: not contacted yet first, then the newest lead at the top down to the oldest
             .annotate(contacted=Case(When(person__last_contacted_at__isnull=True, then=Value(0)), default=Value(1),
                                      output_field=IntegerField()))
             .order_by("contacted", "-received_at"))
    q = request.GET.get("q", "").strip()
    if q:
        leads = leads.filter(Q(person__first_name__icontains=q) | Q(person__last_name__icontains=q)
                             | Q(person__social_handle__icontains=q) | Q(campaign_name__icontains=q))
    by_stage = {stage: [] for stage in BOARD_STAGES}
    for lead in leads:
        by_stage.setdefault(lead.stage, []).append(lead)
    columns = [(stage, stage.label, by_stage[stage]) for stage in BOARD_STAGES]
    return render(request, "people/lead_board.html", {
        "columns": columns, "stale_days": stale_days, "stages": Lead.Stage.choices, "q": q,
        "landed": [Lead.Stage.ARRIVED, Lead.Stage.TREATMENT, Lead.Stage.COMPLETED],
    })


def search(request):
    """Global search (spec §5): names, Facebook names, phones, emails, campaigns and preventiv references."""
    q = request.GET.get("q", "").strip()
    people, campaigns, quotations = [], [], []
    if len(q) >= 2:
        from apps.quotations.models import Quotation

        quotations = list(visible_people(request, Quotation.objects.filter(reference__icontains=q), "person__")
                          .select_related("person")[:20])
        from .views import _search

        people = list(_search(visible_people(request, Person.objects.select_related("patient")), q)[:30])
        if is_admin(request.user):  # campaigns are Meta's: Staff never see them
            campaigns = list(Lead.objects.filter(campaign_name__icontains=q).select_related("person")[:30])
    return render(request, "people/search.html", {"q": q, "people": people, "campaign_leads": campaigns, "quotations": quotations})
