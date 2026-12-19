"""Stage 4 of PLAN_TO_SELL, pilot support: notes to Kartela (4.1) and how much the clinic uses the program (4.2)."""

from datetime import datetime, time, timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from ..support import USERNAME


def save_feedback(user, text, page=""):
    """Keep the note and e-mail it to the developer once the save is committed."""
    from apps.core.models import Feedback

    from ..tasks import send_feedback

    note = Feedback.objects.create(user=user, text=text.strip()[:2000], page=(page or "")[:300])
    transaction.on_commit(lambda: send_feedback.delay(note.pk))
    return note


def send_feedback(pk):
    """E-mail one note to the developer (settings.DEVELOPER). Safe to run twice: a note is sent once."""
    from django.core.mail import send_mail

    from apps.core.models import ClinicSettings, Feedback

    with transaction.atomic():
        note = Feedback.objects.select_for_update().filter(pk=pk, sent_at__isnull=True).first()
        if note is None or not settings.DEVELOPER.get("email"):
            return False
        clinic = ClinicSettings.get().name
        who = note.user.get_username() if note.user else "?"
        send_mail(f"Kartela: shënim nga {clinic}",
                  f"Klinika: {clinic}\nNga: {who}\nFaqja: {note.page or '-'}\nMë: {timezone.localtime(note.created_at):%d.%m.%Y %H:%M}\n\n{note.text}",
                  None, [settings.DEVELOPER["email"]])
        note.sent_at = timezone.now()
        note.save(update_fields=["sent_at"])
    return True


def _span(monday):
    """The week's start and end as aware datetimes (local time), for created_at / at fields."""
    tz = timezone.get_current_timezone()
    start = timezone.make_aware(datetime.combine(monday, time.min), tz)
    return start, start + timedelta(days=7)


def weekly_usage(weeks=8, today=None):
    """[{week, patients, visits, receipts, payments, logins, people}] newest week first. Sample data is left out."""
    from apps.audit.models import AuditLog
    from apps.clinic.models import Receipt
    from apps.finance.models import Payment
    from apps.people.models import Person
    from apps.visits.models import Visit

    today = today or timezone.localdate()
    this_monday = today - timedelta(days=today.weekday())
    rows = []
    for back in range(weeks):
        monday = this_monday - timedelta(weeks=back)
        start, end = _span(monday)
        logins = AuditLog.objects.filter(action=AuditLog.Action.LOGIN, at__gte=start, at__lt=end).exclude(
            user_label=USERNAME)  # Kartela support is not the clinic using it
        rows.append({
            "week": monday,
            "patients": Person.objects.filter(is_sample=False, created_at__gte=start, created_at__lt=end).count(),
            "visits": Visit.objects.filter(is_sample=False, status=Visit.Status.DONE, date__gte=monday,
                                           date__lt=monday + timedelta(days=7)).count(),
            "receipts": Receipt.objects.filter(visit__is_sample=False, created_at__gte=start, created_at__lt=end).count(),
            "payments": Payment.objects.filter(is_sample=False, date__gte=monday, date__lt=monday + timedelta(days=7))
            .exclude(status=Payment.Status.OPENING).count(),  # an imported credit is not this week's work
            "logins": logins.count(),
            "people": logins.exclude(user=None).values("user").distinct().count(),
        })
    return rows


def operational_counts(now):
    """Current workload for the platform operator. Return counts only."""
    from apps.clinic.models import DoctorRequest, Message, ScanIntake
    from apps.visits.models import Appointment

    return {
        "appointments_next_7d": Appointment.objects.filter(
            visit__is_sample=False, visit__person__is_sample=False, visit__archived_at=None,
            visit__person__archived_at=None, status=Appointment.Status.PLANNED,
            starts_at__gte=now, starts_at__lt=now + timedelta(days=7)).count(),
        "doctor_requests": DoctorRequest.objects.filter(
            person__is_sample=False, person__archived_at=None, outcome="", starts_at__gt=now).count(),
        "scan_reviews": ScanIntake.objects.filter(status=ScanIntake.Status.REVIEW).count(),
        "message_problems": Message.objects.filter(person__is_sample=False, person__archived_at=None,
                                                   status__in=[Message.Status.FAILED, Message.Status.UNKNOWN]).count(),
    }


def last_seen():
    """Every active user with the time they last logged in (None = never): who in the clinic really uses it."""
    from django.contrib.auth import get_user_model

    return list(get_user_model().objects.filter(is_active=True).exclude(username=USERNAME).order_by("-last_login", "username"))

