"""3.6 Billing, the technical part: each clinic's copy knows until when it is paid (set from Kartela's control page,
apps/core/control.py, or PAID_UNTIL in Coolify).

- 7 days before: the Owner sees a reminder;
- after the date: everyone with Admin sees a warning for GRACE_DAYS;
- then the copy is paused: everything can still be read and exported (the data is the clinic's), nothing new is saved.
No PAID_UNTIL (DREAM, a local copy) = never paused. Invoices are the owner's own job (fiscal, OWNER_LIST)."""

from datetime import timedelta

from django.conf import settings
from django.contrib import messages
from django.shortcuts import redirect
from django.utils import timezone
from django.utils.translation import gettext as _

REMIND_DAYS = 7


def status(today=None):
    """None, "due", "overdue" or "paused", and the date it applies to."""
    from .control import paid_until as stored

    paid_until = stored()  # 5.2: the date set from Kartela's control page, else PAID_UNTIL
    if not paid_until:
        return None, None
    today = today or timezone.localdate()
    grace_end = paid_until + timedelta(days=settings.PAID_GRACE_DAYS)
    if today > grace_end:
        return "paused", paid_until
    if today > paid_until:
        return "overdue", grace_end
    if today >= paid_until - timedelta(days=REMIND_DAYS):
        return "due", paid_until
    return None, None


# logging in and out, language, keep-alive, a note to Kartela, and Kartela's control calls (to un-pause it)
OPEN_WHEN_PAUSED = {"accounts", "set_language", "alive", "feedback", "control_paid_until", "control_package"}


class PausedMiddleware:
    """A paused copy refuses every save (POST) except logging in and out."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_view(self, request, view, args, kwargs):
        if request.method != "POST" or status()[0] != "paused":
            return None
        match = request.resolver_match
        if match and (match.namespace in OPEN_WHEN_PAUSED or match.url_name in OPEN_WHEN_PAUSED):
            return None
        messages.error(request, _("This copy of Kartela is paused because the subscription was not renewed. "
                                  "Everything can still be read and downloaded; to save again, contact Kartela."))
        return redirect(request.META.get("HTTP_REFERER") or "/")
