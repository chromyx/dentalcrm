"""3.6 Billing, the technical part: each clinic's copy knows until when it is paid (set from Kartela's control page,
apps/core/control.py, or PAID_UNTIL in Coolify).

- 7 days before: the Owner sees a reminder;
- after the date: everyone with Admin sees a warning for GRACE_DAYS;
- then the copy is paused: staff can read existing patient charts.
No PAID_UNTIL (DREAM, a local copy) = never paused. Invoices are the owner's own job (fiscal, OWNER_LIST).
A free pilot (set per clinic from the control page) comes before every date: no reminder, warning or pause until the
operator starts charging that clinic. Its review date is only a note."""

from datetime import timedelta
from functools import wraps

from django.conf import settings
from django.contrib import messages
from django.shortcuts import redirect
from django.utils import timezone
from django.utils.translation import gettext as _

REMIND_DAYS = 7


def while_active(job):
    """Hold clinic jobs during a pause. Backup and recovery tasks remain available."""
    @wraps(job)
    def run(*args, **kwargs):
        if state()[0] == "paused":
            return 0
        return job(*args, **kwargs)
    return run


def state(today=None):
    """P2f, the billing states told apart, and the date each one applies to: "pilot" (free, review date or None),
    "trial" (free trial running, until), "paid" (until), "due" (renewal within REMIND_DAYS, end),
    "grace" (after the end, grace until), "paused" (end), or "open" (no date at all: never paused).
    A trial counts like a paid period: the copy runs until the later of the two dates."""
    from .control import paid_until as stored
    from .control import pilot, trial_until

    free, review = pilot()
    if free:
        return "pilot", review
    paid, trial = stored(), trial_until()  # 5.2: the dates set from Kartela's control page (paid: else PAID_UNTIL)
    if not paid and not trial:
        return "open", None
    today = today or timezone.localdate()
    end = max(d for d in (paid, trial) if d)
    grace_end = end + timedelta(days=settings.PAID_GRACE_DAYS)
    if today > grace_end:
        return "paused", end
    if today > end:
        return "grace", grace_end
    if today >= end - timedelta(days=REMIND_DAYS):
        return "due", end
    if paid and today <= paid:
        return "paid", paid
    return "trial", trial


def status(today=None):
    """None, "due", "overdue" or "paused", and the date it applies to (the pages' banner; see state() for all four)."""
    name, when = state(today)
    return {"due": ("due", when), "grace": ("overdue", when), "paused": ("paused", when)}.get(name, (None, None))


# logging in and out, language, keep-alive, a note to Kartela, and Kartela's control calls (to un-pause it)
OPEN_WHEN_PAUSED = {
    "accounts:login", "accounts:logout", "set_language", "core:alive", "core:feedback",
    # "Forgot password?" and the e-mail confirmation link: a paused copy still lets people log in
    "accounts:password_reset", "accounts:password_reset_done", "accounts:password_reset_confirm",
    "accounts:password_reset_complete", "accounts:email_confirm",
    "core:control_paid_until", "core:control_package",
    # A1: Kartela support enters a paused copy too (and sees what the clinic sees)
    "core:control_support", "core:support_enter", "core:support_leave",
    # Q1-2/3 (Claude): Kartela's status call, the hosting check and the logo/icons the login page and menu show
    "core:control_status", "core:health", "core:manifest", "core:app_icon", "core:clinic_logo",
    # WhatsApp's signed calls only come in (delivery, STOP): a withdrawn consent is never lost; nothing is sent
    "clinic:whatsapp_webhook",
}
PATIENT_READS = {
    "people:patient_list", "people:detail", "people:photo", "documents:detail", "documents:preview",
    "documents:original", "documents:consent_pdf", "documents:compare_image",
}


class PausedMiddleware:
    """Restrict paused installations to authorized chart reads and essential controls."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_view(self, request, view, args, kwargs):
        if status()[0] != "paused":
            return None
        match = request.resolver_match
        if match and match.view_name in OPEN_WHEN_PAUSED:
            return None
        if match and match.view_name in PATIENT_READS and request.method in ("GET", "HEAD"):
            return None
        messages.error(request, _("Kartela is paused. You can view existing patients."))
        return redirect("people:patient_list")
