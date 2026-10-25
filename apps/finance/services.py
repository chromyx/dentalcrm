"""Expense summaries for the patient file. Amounts are never added across currencies."""

from decimal import Decimal

from .models import Expense


def summary(person):
    """Totals per group and currency, cancelled costs left out:
    [{"group": "travel", "label": "Travel and stay", "totals": {"EUR": Decimal, ...}}, ...] in a fixed order."""
    totals = {}
    for e in Expense.objects.filter(person=person).exclude(status=Expense.Status.CANCELLED):
        group = totals.setdefault(e.group, {})
        group[e.currency] = group.get(e.currency, Decimal("0")) + e.amount
    return [{"group": g.value, "label": g.label, "totals": totals[g.value]} for g in Expense.Group if g.value in totals]
