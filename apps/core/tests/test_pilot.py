"""Stage 4, pilot support: note to Kartela (4.1), usage (4.2), import template in Albanian (4.3), what's new (4.4)."""

from datetime import date, datetime, timedelta
from io import BytesIO
from unittest.mock import patch

import pytest
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone
from openpyxl import load_workbook

from apps.audit.models import AuditLog
from apps.core.models import Feedback
from apps.core.services import pilot
from apps.people.models import Person
from apps.visits.models import Visit

pytestmark = pytest.mark.django_db
DEV = {"name": "Kartela Support", "phone": "+355690000000", "phone_display": "+355 69 000 0000",
       "email": "support@example.com", "initials": "KS"}


@pytest.fixture
def staff(client, django_user_model):
    client.force_login(django_user_model.objects.create_user("reception", password="x" * 12))
    return client


@pytest.fixture
def owner(client, django_user_model):
    client.force_login(django_user_model.objects.create_superuser("owner", password="x" * 12))
    return client


@override_settings(DEVELOPER=DEV)
def test_a_note_is_kept_and_mailed_once(staff, django_capture_on_commit_callbacks):
    page = reverse("people:patient_list")
    form = staff.get(reverse("core:feedback") + "?from=" + page)
    assert form.status_code == 200 and page in form.content.decode()
    with django_capture_on_commit_callbacks(execute=True):
        response = staff.post(reverse("core:feedback"), {"text": "Fjala 'Leadet' duket e çuditshme", "page": page})
    assert response.status_code == 302 and response.url == page
    note = Feedback.objects.get()
    assert note.user.username == "reception" and note.page == page and note.sent_at
    assert len(mail.outbox) == 1 and mail.outbox[0].to == ["support@example.com"]
    assert "reception" in mail.outbox[0].body and page in mail.outbox[0].body
    assert pilot.send_feedback(note.pk) is False and len(mail.outbox) == 1  # safe twice


def test_an_empty_note_or_an_outside_page_is_not_kept(staff):
    staff.post(reverse("core:feedback"), {"text": "  "})
    assert not Feedback.objects.exists()
    response = staff.post(reverse("core:feedback"), {"text": "Hello", "page": "https://example.org/x"})
    assert response.url == reverse("core:home") and Feedback.objects.get().page == ""


def test_the_owner_sees_and_ticks_notes_staff_do_not(owner, client, django_user_model):
    note = Feedback.objects.create(text="Printeri pret faturën")
    assert "Printeri pret faturën" in owner.get(reverse("core:feedback_list")).content.decode()
    assert "Notes to Kartela" in owner.get(reverse("core:settings")).content.decode()
    owner.post(reverse("core:feedback_done", args=[note.pk]))
    note.refresh_from_db()
    assert note.done_at
    client.force_login(django_user_model.objects.create_user("rec2", password="x" * 12))
    assert client.get(reverse("core:feedback_list")).status_code == 404
    assert client.get(reverse("core:usage")).status_code == 404


def test_a_paused_copy_still_takes_a_note(staff):
    with override_settings(PAID_UNTIL=timezone.localdate() - timedelta(days=60), PAID_GRACE_DAYS=14):
        staff.post(reverse("core:feedback"), {"text": "Duam të vazhdojmë"})
    assert Feedback.objects.filter(text="Duam të vazhdojmë").exists()


def _at(day, hour=10):
    return timezone.make_aware(datetime.combine(day, datetime.min.time()) + timedelta(hours=hour))


def test_weekly_usage_counts_each_week_and_leaves_sample_data_out(django_user_model):
    today = date(2027, 3, 10)  # a Wednesday; its week starts on 8 March
    user = django_user_model.objects.create_user("rec", password="x" * 12)
    real = Person.objects.create(first_name="Arta", last_name="Hoxha")
    real.created_at = _at(date(2027, 3, 9))
    real.save()
    Person.objects.create(first_name="Demo", last_name="X", is_sample=True)
    Visit.objects.create(person=real, status=Visit.Status.DONE, date=date(2027, 3, 2))
    Visit.objects.create(person=real, status=Visit.Status.BOOKED, date=date(2027, 3, 9))
    with patch("django.utils.timezone.now", return_value=_at(date(2027, 3, 8))):  # audit rows cannot be changed later
        AuditLog.objects.create(action=AuditLog.Action.LOGIN, user=user, user_label="rec")
    weeks = pilot.weekly_usage(weeks=3, today=today)
    assert [w["week"] for w in weeks] == [date(2027, 3, 8), date(2027, 3, 1), date(2027, 2, 22)]
    assert (weeks[0]["patients"], weeks[0]["visits"], weeks[0]["logins"], weeks[0]["people"]) == (1, 0, 1, 1)
    assert (weeks[1]["patients"], weeks[1]["visits"], weeks[1]["logins"]) == (0, 1, 0)


def test_usage_page_for_the_owner(owner):
    response = owner.get(reverse("core:usage"))
    assert response.status_code == 200 and len(response.context["weeks"]) == 8
    assert "owner" in response.content.decode()


def test_whats_new_for_everyone_and_linked_from_the_menu(staff):
    response = staff.get(reverse("core:whats_new"))
    assert response.status_code == 200 and "Note to Kartela" in response.content.decode()
    menu = staff.get(reverse("clinic:home")).content.decode()
    assert reverse("core:whats_new") in menu and reverse("core:feedback") in menu


def test_import_takes_albanian_column_names(owner):
    csv = "emri;mbiemri;telefoni;alergjitë;detyrimi;monedha\nDea;Lika;0691234568;penicilinë;5000;ALL\n".encode()
    response = owner.post(reverse("people:patient_import"), {"file": SimpleUploadedFile("l.csv", csv), "apply": "1"})
    assert not response.context["bad"]
    dea = Person.objects.get(first_name="Dea", last_name="Lika")
    assert dea.phone == "+355691234568" and dea.allergies == "penicilinë"


def test_the_empty_excel_list_has_the_columns_the_import_reads(owner):
    from apps.people import importer

    response = owner.get(reverse("people:patient_import_template"))
    assert response.status_code == 200 and response["Content-Disposition"].endswith('.xlsx"')
    book = load_workbook(BytesIO(response.content))
    header = [c.value for c in book.worksheets[0][1]]
    assert len(header) == len(importer.COLUMNS) and len(book.worksheets) == 2
    assert {importer.ALBANIAN.get(h, h) for h in header} == set(importer.COLUMNS)
    upload = SimpleUploadedFile("t.xlsx", response.content)
    assert importer.read(upload) == []  # an empty list imports nothing
