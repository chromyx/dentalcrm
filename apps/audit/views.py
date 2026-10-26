from datetime import datetime

from django.contrib.contenttypes.models import ContentType
from django.core.paginator import Paginator
from django.shortcuts import render
from django.utils import timezone

from apps.backups.views import staff_member_required

from .models import AuditLog


def _date(value):
    try:
        return timezone.make_aware(datetime.strptime(value, "%Y-%m-%d"))
    except (TypeError, ValueError):
        return None


@staff_member_required
def history(request):
    logs = AuditLog.objects.select_related("content_type")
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
        "types": used_types,
        "filters": {"action": action, "type": type_id, "q": query,
                    "from": request.GET.get("from", ""), "to": request.GET.get("to", "")},
        "query_string": params.urlencode(),
    })
