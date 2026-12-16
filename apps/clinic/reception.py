"""ID2. Staff scheduling tasks. Proposals are internal and never send a message."""
from datetime import timedelta

from django import forms
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.translation import gettext as _, gettext_lazy
from django.views.decorators.http import require_POST

from apps.people.access import visible_people
from apps.visits import services
from . import hours
from .models import ReceptionTask

LABELS = {
    "request": gettext_lazy("Change requested"),
    "claim": gettext_lazy("Claim request"),
    "release": gettext_lazy("Return to queue"),
    "callback": gettext_lazy("Schedule callback"),
    "offer": gettext_lazy("Save proposed time"),
    "move": gettext_lazy("Confirm new time"),
    "cancel": gettext_lazy("Confirm cancellation"),
    "keep": gettext_lazy("Keep original time"),
    "stale": gettext_lazy("Close outdated request"),
}


def enqueue(reply):
    m = reply.original
    if reply.intent != "reschedule" or not m or not m.appointment_id:
        return
    task, created = ReceptionTask.objects.select_for_update().get_or_create(
        appointment_id=m.appointment_id, person_id=m.person_id, original_start=m.expires_at,
        closed_at=None, defaults={"due_at": min(reply.received_at + timedelta(hours=2), m.expires_at)})
    if not created:
        task.revision += 1
        task.save(update_fields=["revision"])
    task.events.create(action="request", reply=reply)


def visible(request):
    return visible_people(request, ReceptionTask.objects.all(), "person__").select_related(
        "person", "owner", "appointment__visit")


def current(task, now):
    a = task.appointment
    return (a.visit.person_id == task.person_id and not task.person.is_archived and not a.visit.is_archived
            and a.status == a.Status.PLANNED and a.starts_at == task.original_start and a.starts_at > now)


def queue(request):
    from .quote_queue import pro
    from .models import MessagingSettings
    quote_tasks = pro() and MessagingSettings.get().quote_tasks
    history = request.GET.get("show") == "closed"
    rows = visible(request).filter(closed_at__isnull=not history).prefetch_related("events__actor")
    rows = rows.order_by("-closed_at" if history else "due_at", "pk")
    page = Paginator(rows, 25).get_page(request.GET.get("page"))
    now = timezone.now()
    for task in page:
        task.stale = not current(task, now)
        task.overdue = task.due_at <= now
        task.mine = task.owner_id == request.user.pk
        task.available = not task.owner or not task.owner.is_active
        task.slot_version = services.version(task.appointment)
        task.result = LABELS.get(task.outcome)
        task.log = sorted(task.events.all(), key=lambda e: e.pk)
        for event in task.log:
            event.label = LABELS[event.action]
    return render(request, "clinic/reception.html", {"page": page, "history": history, "nav_active": "clinic", "quote_tasks": quote_tasks})


@transaction.atomic
def apply(request, pk):
    task = get_object_or_404(visible(request).select_for_update(of=("self",)), pk=pk)
    data, now = request.POST, timezone.now()
    action = data.get("action")
    a = task.appointment
    changed = _("This request changed. Reload the queue and try again.")
    if task.closed_at or data.get("revision") != str(task.revision) or data.get("slot") != services.version(a):
        raise ValidationError(changed)
    target = None
    if action == "claim" and (not task.owner or not task.owner.is_active):
        task.owner = request.user
    elif task.owner_id != request.user.pk:
        raise ValidationError(changed)
    elif action == "release":
        task.owner = None
    elif action == "stale" and not current(task, now):
        task.closed_at, task.outcome = now, action
    elif not current(task, now):
        raise ValidationError(changed)
    elif action in ("callback", "offer"):
        target = forms.DateTimeField().clean(data.get("when"))
        if target <= now or (action == "callback" and target >= task.original_start):
            raise ValidationError(_("Choose a future time. Callbacks must precede the appointment."))
        if action == "callback":
            task.due_at = target
        else:
            if target == task.original_start:
                raise ValidationError(_("Choose a different appointment time."))
            a.starts_at = target
            if services.clashes(a):
                raise ValidationError(_("This time is unavailable. Choose another slot."))
            hours.check(a.visit.doctor, target, a.duration_minutes)  # ID6
            task.proposed_at = target
    elif action in ("move", "cancel", "keep"):
        if data.get("confirmed") != "yes":
            raise ValidationError(_("Confirm the patient's decision first."))
        if action == "move":
            target = task.proposed_at
            if not target or target <= now:
                raise ValidationError(_("Choose a different appointment time."))
            a.starts_at = target
        elif action == "cancel":
            a.status = a.Status.CANCELLED
        if action != "keep":
            services.save_appointment(a, page_version=data["slot"])
        task.closed_at, task.outcome = now, action
    else:
        raise ValidationError(changed)
    task.revision += 1
    task.save()
    task.events.create(action=action, actor=request.user, target=target)


@require_POST
def update(request, pk):
    try:
        apply(request, pk)
    except ValidationError as exc:
        messages.error(request, " ".join(exc.messages))
    else:
        messages.success(request, _("Saved."))
    return redirect("clinic:reception")
