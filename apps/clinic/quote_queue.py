"""Pro follow-up reminders for staff only. Never send anything to a patient."""
from datetime import timedelta

from django import forms
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db import transaction
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.translation import gettext as _, gettext_lazy
from django.views.decorators.http import require_POST

from apps.audit import recorder
from apps.core import modules, plans
from apps.finance.ledger import received
from apps.finance.models import Payment
from apps.people.access import visible_people
from apps.people.models import ContactEvent
from apps.quotations.models import QuotationVersion
from apps.visits.models import Appointment
from .messaging import address, shared, stopped
from .models import MessagingSettings, QuoteTask, WhatsAppReply

RESULT = {"replied": gettext_lazy("Patient responded"), "booked": gettext_lazy("Appointment booked"),
          "accepted": gettext_lazy("Accepted"), "declined": gettext_lazy("Declined"),
          "consent": gettext_lazy("No contact consent"), "closed": gettext_lazy("Closed"),
          "no_answer": gettext_lazy("No answer"), "superseded": gettext_lazy("Replaced")}


def pro():
    return plans.held()["plan"] == "pro" and modules.on("preventiva") and modules.on("quote_followups")  # A3


def permitted(p, channel, config):
    return (channel in ("whatsapp", "sms", "email") and getattr(p, "consent_" + channel)
            and address(p, channel) and (channel != "whatsapp" or not stopped(address(p, channel), config)))


def schedule(version):
    """True means this installation uses ID4 in place of the older single reminder."""
    if not pro():
        return False
    config = MessagingSettings.get()
    if not config.quote_tasks:
        return False
    p = version.quotation.person
    channel = next((c for c in (p.message_channel, "whatsapp", "email", "sms") if permitted(p, c, config)), None)
    if channel and not p.is_archived:
        with recorder.system():
            for day in (7, 30):
                QuoteTask.objects.get_or_create(version=version, day=day, defaults={
                    "channel": channel, "due": timezone.localdate(version.sent_at) + timedelta(days=day)})
    return True


def stop_reason(task, config):
    v = task.version
    p = v.quotation.person
    if v.quotation.is_archived or p.is_archived or v.status not in ("sent", "expired"):
        return v.status if v.status in ("accepted", "declined") else "closed"
    if v.quotation.versions.filter(sent_at__gt=v.sent_at).exists():
        return "superseded"
    if not permitted(p, task.channel, config):
        return "consent"
    if Appointment.objects.filter(visit__person=p, visit__archived_at=None, created_at__gte=v.sent_at,
                                  status__in=["planned", "done"]).exists():
        return "booked"
    if ContactEvent.objects.filter(person=p, at__gte=v.sent_at).exclude(outcome__in=["no_answer", "left_message"]).exists():
        return "replied"
    # Only an answer to one of our messages, from a number no one else has, is surely this patient's. A shared number or
    # an unmatched message waits in WhatsApp replies for review: staff then record the contact themselves.
    numbers = WhatsAppReply.objects.filter(original__person=p, received_at__gte=v.sent_at).values_list("original__to", flat=True)
    return "replied" if any(not shared(n, p) for n in set(numbers)) else ""


def close(version_id, outcome, skip=None, **only):
    """Close a quotation's open tasks row by row, so each one is in the history. The quotation is locked first, as in
    action(): the job and a desk never wait for each other."""
    with transaction.atomic():
        QuotationVersion.objects.select_for_update().get(pk=version_id)
        for task in QuoteTask.objects.select_for_update().filter(version_id=version_id, outcome="", **only).exclude(pk=skip):
            task.outcome, task.closed_at = outcome, timezone.now()
            task.save(update_fields=["outcome", "closed_at"])


def synchronize(rows, config):
    with recorder.system():  # the CRM's own work
        _synchronize(rows, config)


def _synchronize(rows, config):
    for task in rows.filter(outcome="").select_related("version__quotation__person").order_by("pk").iterator():
        reason = stop_reason(task, config)
        if reason:
            close(task.version_id, reason)
        elif task.day == 7 and timezone.localdate() >= timezone.localdate(task.version.sent_at) + timedelta(days=30):
            close(task.version_id, "superseded", day=7)


def refresh():
    if pro() and (config := MessagingSettings.get()).quote_tasks:
        synchronize(QuoteTask.objects.all(), config)


def visible(request):
    if not pro() or not MessagingSettings.get().quote_tasks:
        raise Http404
    return visible_people(request, QuoteTask.objects.all(), "version__quotation__person__")


def inbox(request):
    rows = visible(request)
    synchronize(rows, MessagingSettings.get())
    today = timezone.localdate()
    show = request.GET.get("show", "due")
    if show not in ("due", "upcoming", "closed"):
        show = "due"
    opened = rows.filter(outcome="")
    selected = {"upcoming": opened.filter(due__gt=today), "closed": rows.exclude(outcome="")}.get(
        show, opened.filter(due__lte=today))
    page = Paginator(selected.select_related("owner", "version__quotation__person").order_by(
        "-closed_at" if show == "closed" else "due", "pk"), 30).get_page(request.GET.get("page"))
    for t in page:
        t.result = RESULT.get(t.outcome)
        t.mine = t.owner_id == request.user.pk
        t.expired = bool(t.version.valid_until and t.version.valid_until < today)
        t.contact = address(t.version.quotation.person, t.channel) if not t.outcome else ""
    context = {"page": page, "show": show, "today": today, "nav_active": "clinic"}
    if request.user.is_superuser:
        ids = rows.values("version_id")
        context["accepted"] = QuotationVersion.objects.filter(pk__in=ids, status="accepted").count()
        context["collected"] = received(Payment.objects.filter(visit__quotation_version_id__in=ids))
    return render(request, "clinic/quote_queue.html", context)


@require_POST
@transaction.atomic
def action(request, pk):
    rows = visible(request)
    ref = get_object_or_404(rows, pk=pk)
    QuotationVersion.objects.select_for_update().get(pk=ref.version_id)
    task = get_object_or_404(rows.select_for_update(of=("self",)).select_related("version__quotation__person"), pk=pk)
    cmd = request.POST.get("action")
    if task.outcome or str(task.revision) != request.POST.get("revision"):
        messages.error(request, _("This request changed. Reload the queue and try again."))
        return redirect("clinic:quote_queue")
    reason = stop_reason(task, MessagingSettings.get())
    if not reason and task.day == 7 and timezone.localdate() >= timezone.localdate(task.version.sent_at) + timedelta(days=30):
        with recorder.system():
            close(task.version_id, "superseded", day=7)
        return redirect("clinic:quote_queue")
    if reason:
        with recorder.system():
            close(task.version_id, reason)
    elif cmd == "claim" and (not task.owner or not task.owner.is_active):
        task.owner = request.user
    elif task.owner_id != request.user.pk:
        raise Http404
    elif cmd == "release":
        task.owner = None
    elif cmd == "defer":
        try:
            day = forms.DateField().clean(request.POST.get("due"))
        except ValidationError:
            day = None
        if not day or day <= timezone.localdate() or (task.day == 7 and day >= timezone.localdate(
                task.version.sent_at) + timedelta(days=30)):
            messages.error(request, _("Choose a future date before the next follow-up."))
            return redirect("clinic:quote_queue")
        task.due = day
    elif cmd in ("replied", "closed", "no_answer"):
        if cmd == "no_answer" and task.due > timezone.localdate():
            raise Http404
        task.outcome, task.closed_at = cmd, timezone.now()
        if cmd != "no_answer":
            close(task.version_id, cmd, skip=pk)
    else:
        raise Http404
    if not reason:
        task.revision += 1
        task.save()
    return redirect("clinic:quote_queue")
