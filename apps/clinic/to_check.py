"""ID7: one list of everything from the lab and the scanner that waits for a person, with where it came from and why:
scans held (apps/clinic/scans.py), bills held (finance.bill_intake), e-mails that fail every time and a mailbox that
cannot be read (apps/clinic/lab.py). Administrators only, like each of those pages; a scan that names an Owner-only
patient's order stays the Owner's. Nothing is decided here: each row opens the page where it is put right."""

from datetime import timedelta

from django.contrib import messages
from django.db import transaction
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET, require_POST

from apps.people.access import admin_only

from . import scans
from .lab import NOT_SENT
from .models import LabMailbox, MailTrouble

SILENT = timedelta(minutes=30)  # the mailbox is read every 5 minutes: longer without it means the worker stopped


def rows(request):
    from apps.finance.models import BillIntake

    from .views import _scans_for

    box, now, out, hidden = LabMailbox.get(), timezone.now(), [], scans.hidden_codes(request)
    since = box.failing_since or (box.last_checked if box.last_checked and box.last_checked < now - SILENT else None)
    if box.ready and since:
        out.append({"source": _("Lab mailbox"), "when": since, "detail": "", "subject": "", "sender": "",
                    "reason": _("The mailbox did not send every e-mail it has. A scan or a bill may be missing.")
                    if box.last_error == NOT_SENT else
                    _("The mailbox cannot be read. New scans and bills do not arrive until it works again.")})
    for t in MailTrouble.objects.filter(closed_at=None):
        if scans.is_hidden(t, hidden):
            continue
        out.append({"source": _("E-mail"), "when": t.first_at, "subject": t.subject, "sender": t.sender, "trouble": t.pk,
                    "reason": _("This e-mail fails every time. Open it in the mailbox and handle it by hand."),
                    "detail": f"{t.error} · {t.tries}×"})
    for i in _scans_for(request)[0]:
        out.append({"source": _("Scan"), "when": i.received_at, "subject": i.subject, "sender": i.sender,
                    "reason": i.reason_text, "detail": i.detail, "url": reverse("clinic:scans") + f"#scan-{i.pk}"})
    for b in BillIntake.objects.filter(status=BillIntake.Status.REVIEW):
        if scans.is_hidden(b, hidden):
            continue
        out.append({"source": _("Lab bill"), "when": b.received_at, "subject": b.subject, "sender": b.sender,
                    "reason": b.reason_text, "detail": b.detail, "url": reverse("finance:bills_received")})
    return sorted(out, key=lambda r: r["when"])


@admin_only
@require_GET
def page(request):
    return render(request, "clinic/to_check.html", {"rows": rows(request), "nav_active": "clinic"})


@admin_only
@require_POST
@transaction.atomic
def close_trouble(request, pk):
    """A person dealt with this e-mail in the mailbox: it is not tried again (marked read at the next check)."""
    row = get_object_or_404(MailTrouble.objects.select_for_update(), pk=pk)
    if scans.is_hidden(row, scans.hidden_codes(request)):
        raise Http404
    if row.closed_at is None:
        row.closed_at, row.closed_by = timezone.now(), request.user
        row.save()
    messages.success(request, _("Saved."))
    return redirect("clinic:to_check")


@admin_only
@require_GET
def scan_file(request, pk, n):
    """Look at a file of a scan still waiting, before linking it to an order."""
    from .views import _scans_for

    intake = next((i for i in _scans_for(request)[0] if i.pk == pk), None)
    kept = scans.kept_files(intake) if intake else []
    if not 0 < n <= len(kept):
        raise Http404
    _name, data = kept[n - 1]
    kind = {b"%PDF-": "application/pdf", b"\xff\xd8\xff": "image/jpeg"}
    response = HttpResponse(data, content_type=next((v for k, v in kind.items() if data.startswith(k)), "image/png"))
    response["Content-Disposition"] = "inline"
    response["Cache-Control"] = "private, no-store"
    return response
