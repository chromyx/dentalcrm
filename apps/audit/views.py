from datetime import datetime

from django.contrib.contenttypes.models import ContentType
from django.core.paginator import Paginator
from django.shortcuts import render
from django.utils import timezone

from apps.people.access import admin_only

from .models import AuditLog


def _date(value):
    try:
        return timezone.make_aware(datetime.strptime(value, "%Y-%m-%d"))
    except (TypeError, ValueError):
        return None


@admin_only
def history(request):
    """Who changed what, when: the Owner and the Admins see everything staff do (owner, 2026-12-11). Admins never see
    the Owner's own people (Older leads)."""
    logs = AuditLog.objects.select_related("content_type")
    if not request.user.is_superuser:
        from apps.people.models import Lead, Person

        hidden = [str(pk) for pk in Person.all_objects.filter(owner_only=True).values_list("pk", flat=True)]
        logs = logs.exclude(content_type=ContentType.objects.get_for_model(Person), object_id__in=hidden)
        logs = logs.exclude(content_type=ContentType.objects.get_for_model(Lead),
                            object_id__in=[str(pk) for pk in Lead.all_objects.filter(person__owner_only=True).values_list("pk", flat=True)])
    who = request.GET.get("who", "")
    if who:
        logs = logs.filter(user_label=who)
    action = request.GET.get("action", "")
    type_id = request.GET.get("type", "")
    query = request.GET.get("q", "").strip()
    start, end = _date(request.GET.get("from")), _date(request.GET.get("to"))

    if action in AuditLog.Action.values:
        logs = logs.filter(action=action)
    if type_id.isdigit():
        logs = logs.filter(content_type_id=int(type_id))
    if query:
        logs = logs.filter(object_repr__icontains=query)
    if start:
        logs = logs.filter(at__gte=start)
    if end:
        logs = logs.filter(at__lt=end + timezone.timedelta(days=1))

    page = Paginator(logs, 50).get_page(request.GET.get("page"))
    used_types = ContentType.objects.filter(
        pk__in=AuditLog.objects.exclude(content_type=None).values("content_type").distinct()
    )
    params = request.GET.copy()
    params.pop("page", None)
    return render(request, "audit/history.html", {
        "page": page,
        "actions": AuditLog.Action.choices,
        "types": used_types, "people": AuditLog.objects.values_list("user_label", flat=True).distinct().order_by("user_label"),
        "filters": {"action": action, "type": type_id, "q": query, "who": who,
                    "from": request.GET.get("from", ""), "to": request.GET.get("to", "")},
        "query_string": params.urlencode(),
    })
