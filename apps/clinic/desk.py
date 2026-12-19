"""Klinika's front desk tabs (owner, 2026-12-17): Klinika → Reception queue → Waiting list → … → Messages, each with
how many rows wait there. templates/clinic/_desk.html, {% desk "<key>" %} on every desk page."""
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.core import modules
from apps.people.access import visible_people

# Parked by the owner (2026-12-18) until we work on them: the pages still open by their address. docs/ROADMAP.md "Parked".
PARKED = {"replies", "messages", "doctors"}


def items(request):
    """[(key, label, url, count, urgent)] in the order the desk works through them."""
    from . import hours, quote_queue
    from .models import Message, MessagingSettings, QuoteTask, ReceptionTask, WaitEntry, WaitOffer
    from .views import visible_replies

    now = timezone.now()
    rows = [("home", "Klinika", "clinic:home", 0, False),
            ("reception", _("Reception queue"),
             "clinic:reception", visible_people(request, ReceptionTask.objects.filter(closed_at=None), "person__").count(), True)]
    if modules.on("waitlist"):  # A3: the clinic's switch
        rows.append(("waitlist", _("Waiting list"), "clinic:waitlist",
                     visible_people(request, WaitOffer.objects.filter(outcome="", expires__gt=now), "entry__person__").count()
                     or visible_people(request, WaitEntry.objects.filter(active=True, until__gte=timezone.localdate()),
                                       "person__").count(), False))
    if quote_queue.pro() and MessagingSettings.get().quote_tasks:
        rows.append(("quotes", _("Quotation follow-ups"), "clinic:quote_queue", visible_people(
            request, QuoteTask.objects.filter(outcome="", due__lte=timezone.localdate()),
            "version__quotation__person__").count(), True))
    rows += [("replies", _("WhatsApp replies"), "clinic:replies",
              visible_replies(request).filter(reviewed_at__isnull=True).count(), True),
             ("messages", _("Messages"), "clinic:messages", visible_people(
                 request, Message.objects.filter(status__in=["failed", "unknown"]), "person__").count(), True),
             ("doctors", _("Requests to doctors"), "clinic:doctor_requests",
              hours.waiting(request).count() + hours.to_tell(request).count(), True)]
    return [(key, label, reverse(name), n, urgent and n > 0) for key, label, name, n, urgent in rows if key not in PARKED]
