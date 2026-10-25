"""Money summaries: per patient (the Money tab) and for the whole clinic (the Finances page).
Amounts are never added across currencies; cancelled costs are never counted."""

from datetime import date, timedelta
from decimal import Decimal

from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from .models import Expense

ZERO = Decimal("0")
PERIODS = [("month", _("This month")), ("last_month", _("Last month")), ("year", _("This year")), ("all", _("All time"))]


def summary(person):
    """Totals per group and currency for one patient:
    [{"group": "travel", "label": "Travel and stay", "totals": {"EUR": Decimal, ...}}, ...] in a fixed order."""
    return _by_group(Expense.objects.filter(person=person))


def _by_group(expenses):
    totals = {}
    for e in expenses.exclude(status=Expense.Status.CANCELLED):
        group = totals.setdefault(e.group, {})
        group[e.currency] = group.get(e.currency, ZERO) + e.amount
    return [{"group": g.value, "label": g.label, "totals": totals[g.value]} for g in Expense.Group if g.value in totals]


def period_range(period, today=None):
    """(first day, last day) of the period; (None, None) for all time."""
    today = today or timezone.localdate()
    if period == "last_month":
        end = today.replace(day=1) - timedelta(days=1)
        return end.replace(day=1), end
    if period == "year":
        return date(today.year, 1, 1), date(today.year, 12, 31)
    if period == "all":
        return None, None
    first = today.replace(day=1)
    return first, (first + timedelta(days=32)).replace(day=1) - timedelta(days=1)


def clinic_overview(period="month"):
    """The clinic's totals for the period, and one row per patient with their costs per group."""
    start, end = period_range(period)
    expenses = Expense.objects.exclude(status=Expense.Status.CANCELLED).select_related("person")
    if start:
        expenses = expenses.filter(date__gte=start, date__lte=end)
    people = {}
    for e in expenses:
        row = people.setdefault(e.person_id, {"person": e.person, "groups": {}, "totals": {}, "count": 0})
        group = row["groups"].setdefault(e.group, {})
        group[e.currency] = group.get(e.currency, ZERO) + e.amount
        row["totals"][e.currency] = row["totals"].get(e.currency, ZERO) + e.amount
        row["count"] += 1
    rows = sorted(people.values(), key=lambda r: -sum(r["totals"].values()))
    for row in rows:
        row["by_group"] = [row["groups"].get(g.value, {}) for g in Expense.Group]
    totals = {}
    for e in expenses:
        totals[e.currency] = totals.get(e.currency, ZERO) + e.amount
    return {"start": start, "end": end, "groups": _by_group(expenses), "totals": totals, "rows": rows,
            "group_labels": [g.label for g in Expense.Group]}
