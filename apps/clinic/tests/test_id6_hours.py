"""ID6: doctors' weekly hours, breaks and absences; a booking outside them is a request the doctor answers; two desks at
once. Fictional patients, a fixed Monday two weeks ahead."""

import threading
from datetime import datetime, time, timedelta

import pytest
from django.core import mail
from django.core.exceptions import ValidationError
from django.db import connections
from django.test import Client
from django.urls import reverse
from django.utils import timezone, translation

from apps.audit.models import AuditLog
from apps.clinic import hours, messaging, waitlist
from apps.clinic.models import Absence, Doctor, DoctorRequest, Message, MessagingSettings, WaitEntry, WorkingHours
from apps.people.models import Person
from apps.people.services import make_patient, merge
from apps.visits import services
from apps.visits.models import Appointment, Visit

pytestmark = pytest.mark.django_db
MONDAY = timezone.localdate() + timedelta(days=14 - timezone.localdate().weekday())


@pytest.fixture(autouse=True)
def english():
    with translation.override("en"):
        yield


def at(hour, minute=0, day=MONDAY):
    return timezone.make_aware(datetime.combine(day, time(hour, minute)))


def patient(first="Arta", **extra):
    p = Person.objects.create(first_name=first, last_name="Sintetike", **extra)
    make_patient(p)
    return p


def working_doctor(name="Doktor Orar"):
    """Monday 09:00–13:00 and 15:00–19:00; Tuesday 09:00–13:00; no other day."""
    d = Doctor.objects.create(name=name)
    d.set_code("482913")
    d.save()
    for weekday, start, end in ((0, 9, 13), (0, 15, 19), (1, 9, 13)):
        WorkingHours.objects.create(doctor=d, weekday=weekday, start=time(start), end=time(end))
    return d


@pytest.fixture
def doctor():
    return working_doctor()


def book(person, start, doctor=None, minutes=60):
    return services.book(person, Appointment(starts_at=start, duration_minutes=minutes), doctor).appointments.get()


def wanted(start, minutes=30, **extra):
    return Appointment(starts_at=start, duration_minutes=minutes, **extra)


@pytest.fixture
def desk(client, django_user_model):
    client.force_login(django_user_model.objects.create_user("reception", password="x" * 12))
    return client


def act(client, row, action, **data):
    return client.post(reverse("clinic:doctor_request_action", args=[row.pk]), {"action": action, **data}, follow=True)


# ---------- the rule ----------

@pytest.mark.parametrize(("start", "minutes", "free"), [
    (at(9), 60, True), (at(12), 60, True), (at(15), 240, True),  # up to the edges
    (at(8, 45), 30, False), (at(12, 30), 60, False), (at(13), 60, False),  # early, into the break, in it
    (at(18, 30), 60, False), (at(10, day=MONDAY + timedelta(days=2)), 30, False),  # late, a day off
    (at(23, 30), 60, False),  # over midnight
])
def test_weekly_hours_and_the_break(doctor, start, minutes, free):
    if free:
        assert book(patient(), start, doctor, minutes)
    else:
        with pytest.raises(hours.OutsideHours, match="is not available"):
            book(patient(), start, doctor, minutes)
        assert not Visit.objects.exists()  # nothing half saved


def test_a_doctor_without_hours_and_no_doctor_are_booked_as_before():
    assert book(patient(), at(21), Doctor.objects.create(name="Pa orar")) and book(patient("Besa"), at(6))


def test_hours_are_local_time_across_the_clock_change(doctor):
    day = datetime(timezone.localdate().year + 1, 7, 1).date()
    winter = datetime(timezone.localdate().year + 2, 1, 10).date()
    for d in (day, winter):
        d += timedelta(days=-d.weekday() % 7)
        assert not hours.problem(doctor, at(9, day=d), 30) and hours.problem(doctor, at(8, 30, day=d), 30)


def test_absence_whole_days_and_part_of_one(doctor):
    Absence.objects.create(doctor=doctor, starts_at=at(0), ends_at=at(0, day=MONDAY + timedelta(days=1)))
    with pytest.raises(hours.OutsideHours, match="absent"):
        book(patient(), at(10), doctor)
    tuesday = MONDAY + timedelta(days=1)
    assert book(patient("Besa"), at(9, day=tuesday), doctor)
    away = Absence.objects.create(doctor=doctor, starts_at=at(11, day=tuesday), ends_at=at(12, day=tuesday))
    assert book(patient("Cela"), at(10, day=tuesday), doctor)  # right before
    with pytest.raises(hours.OutsideHours):
        book(patient("Dea"), at(11, 30, day=tuesday), doctor)
    away.archive()  # back earlier
    assert book(patient("Ema"), at(11, 30, day=tuesday), doctor)


def test_an_appointment_already_there_can_still_be_edited_shortened_or_cancelled(doctor):
    a = book(patient(), at(10), doctor)
    Absence.objects.create(doctor=doctor, starts_at=at(0), ends_at=at(0, day=MONDAY + timedelta(days=1)))
    a.notes, a.duration_minutes = "telefonoi", 30
    services.save_appointment(a)
    a.duration_minutes = 90
    with pytest.raises(hours.OutsideHours):
        services.save_appointment(a)
    a.duration_minutes, a.status = 30, "cancelled"
    services.save_appointment(a)
    a.status = "planned"
    with pytest.raises(hours.OutsideHours):
        services.save_appointment(a)


def test_a_visit_is_not_given_to_a_doctor_who_is_away_then(doctor):
    a = book(patient(), at(14), Doctor.objects.create(name="Tjetri"))
    a.visit.doctor = doctor
    with pytest.raises(hours.OutsideHours):
        services.save_visit(a.visit, [])
    assert Visit.objects.get().doctor.name == "Tjetri"


def test_the_waiting_list_and_reception_respect_them(doctor):
    slot = book(patient("Prior"), at(10), doctor)
    slot.status = "cancelled"
    services.save_appointment(slot)
    entry = WaitEntry.objects.create(person=patient("Pret"), doctor=doctor, minutes=30, until=MONDAY)
    config = MessagingSettings.get()
    config.active = True
    assert waitlist.available(entry, slot, config, timezone.now(), by_message=False)
    Absence.objects.create(doctor=doctor, starts_at=at(0), ends_at=at(0, day=MONDAY + timedelta(days=1)))
    assert not waitlist.available(entry, slot, config, timezone.now(), by_message=False)


# ---------- the request ----------

def test_book_outside_hours_becomes_a_request_and_the_doctor_agrees_with_their_code(desk, doctor):
    person = patient(phone="+355691110000", consent_whatsapp=True)
    config = MessagingSettings.get()
    config.active = config.whatsapp = True
    config.save()
    url = reverse("visits:book") + f"?person={person.pk}"
    data = {"doctor": doctor.pk, "starts_at": f"{MONDAY}T20:00", "duration_minutes": 30, "what": "Urgjencë"}
    page = desk.post(url, data).content.decode()
    assert "is not available" in page and 'name="ask"' in page and not DoctorRequest.objects.exists()
    for _ in range(2):  # pressed twice: one request
        assert desk.post(url, {**data, "ask": "1"}).status_code == 302
    row = DoctorRequest.objects.get()
    assert not Appointment.objects.exists() and not Visit.objects.exists()
    messaging.run(at(10, day=MONDAY - timedelta(days=3)))
    assert not Message.objects.exists()  # the patient hears nothing yet
    for where in (reverse("visits:calendar") + f"?week={MONDAY}", reverse("visits:calendar") + f"?day=1&week={MONDAY}"):
        assert "waiting for the doctor" in desk.get(where).content.decode()
    assert "Requests to doctors</a>" not in desk.get(reverse("clinic:home")).content.decode()  # tab parked 2026-12-18

    assert "types their own code" in act(desk, row, "agree").content.decode()  # reception cannot answer for them
    assert "Wrong code" in act(desk, row, "agree", code="111111").content.decode()
    assert not Appointment.objects.exists()
    act(desk, row, "agree", code="482913")
    row.refresh_from_db()
    a = Appointment.objects.get()
    assert (row.outcome, row.by_doctor, row.appointment) == ("agreed", True, a)
    assert (a.starts_at, a.what, a.visit.doctor, a.visit.person) == (at(20), "Urgjencë", doctor, person)
    messaging.run(at(10, day=MONDAY - timedelta(days=3)))
    assert Message.objects.filter(kind="confirm", status="sent").count() == 1
    assert "changed" in act(desk, row, "decline", code="482913").content.decode()  # answered once
    assert AuditLog.objects.filter(content_type__model="doctorrequest", object_id=str(row.pk)).exists()


def test_the_doctors_own_login_answers_without_a_code_and_sees_only_theirs(doctor, django_user_model):
    doctor.user = django_user_model.objects.create_user("doktor", password="x" * 12)
    doctor.save()
    other = working_doctor("Tjetri")
    mine = hours.ask(patient(), doctor, wanted(at(20)), None)
    theirs = hours.ask(patient("Besa"), other, wanted(at(20)), None)
    client = Client()
    client.force_login(doctor.user)
    page = client.get(reverse("clinic:doctor_requests")).content.decode()
    assert "Arta" in page and "Besa" not in page and 'name="code"' not in page
    assert client.post(reverse("clinic:doctor_request_action", args=[theirs.pk]), {"action": "agree"}).status_code == 404
    act(client, mine, "agree")
    mine.refresh_from_db()
    assert mine.outcome == "agreed" and mine.by_doctor


def test_another_doctors_code_does_not_answer_and_wrong_codes_are_limited(desk, doctor):
    other = Doctor.objects.create(name="Tjetri")
    other.set_code("7777")
    other.save()
    row = hours.ask(patient(), doctor, wanted(at(20)), None)
    assert "not the code of" in act(desk, row, "agree", code="7777").content.decode()
    for _ in range(5):
        act(desk, row, "agree", code="0000")
    assert "Too many wrong codes" in act(desk, row, "agree", code="482913").content.decode()
    row.refresh_from_db()
    assert not row.outcome and not Appointment.objects.exists()


def test_an_administrator_answers_for_the_doctor_and_it_says_so(client, doctor, django_user_model):
    from apps.accounts import privileges

    admin = django_user_model.objects.create_user("admin1", password="x" * 12, is_staff=True)
    privileges.grant(admin, ["schedule"])  # ID9: what every Admin had before 0004
    client.force_login(admin)
    row = hours.ask(patient(), doctor, wanted(at(20)), None)
    act(client, row, "agree")
    row.refresh_from_db()
    assert row.outcome == "agreed" and not row.by_doctor and row.answered_by.username == "admin1"
    assert "admin1, for the doctor" in client.get(reverse("clinic:doctor_requests") + "?show=closed").content.decode()


def test_declined_stays_until_the_patient_is_told(desk, doctor):
    row = hours.ask(patient(phone="+355691110000"), doctor, wanted(at(20)), None)
    act(desk, row, "decline", code="482913")
    page = desk.get(reverse("clinic:doctor_requests")).content.decode()
    assert "Tell the patient it is not possible" in page and "+355691110000" in page and not Appointment.objects.exists()
    act(desk, row, "told")
    assert "Tell the patient it is not possible" not in desk.get(reverse("clinic:doctor_requests")).content.decode()


def test_not_answered_in_time_cannot_be_agreed_and_is_not_forgotten(desk, doctor):
    row = hours.ask(patient(), doctor, wanted(at(20)), None)
    row.starts_at = timezone.now() - timedelta(minutes=5)
    row.save()
    with pytest.raises(ValidationError, match="already passed"):
        hours.answer(row.pk, True, None, True)
    assert "Not answered in time" in desk.get(reverse("clinic:doctor_requests")).content.decode()
    act(desk, row, "told")
    row.refresh_from_db()
    assert row.outcome == "expired"


def test_moving_outside_hours_keeps_the_old_time_until_the_doctor_agrees(desk, doctor):
    a = book(patient(), at(10), doctor)
    url = reverse("visits:appointment_edit", args=[a.pk])
    data = {"starts_at": f"{MONDAY}T20:00", "duration_minutes": 60, "status": "planned", "what": "Kontroll", "notes": "",
            "version": services.version(a)}
    assert 'name="ask"' in desk.post(url, data).content.decode()
    assert desk.post(url, {**data, "ask": "1"}).status_code == 302
    a.refresh_from_db()
    assert a.starts_at == at(10)
    row = DoctorRequest.objects.get()
    act(desk, row, "agree", code="482913")
    a.refresh_from_db()
    assert (a.starts_at, a.what) == (at(20), "Kontroll") and Appointment.objects.count() == 1


def test_dragging_to_a_day_off_offers_to_ask(desk, doctor):
    a = book(patient(), at(10), doctor)
    url, wednesday = reverse("visits:appointment_move", args=[a.pk]), MONDAY + timedelta(days=2)
    refused = desk.post(url, {"date": wednesday})
    assert refused.status_code == 409 and refused.headers["X-Ask-Doctor"] == "1"
    assert desk.post(url, {"date": wednesday, "ask": "1"}).status_code == 202
    a.refresh_from_db()
    assert a.starts_at == at(10) and DoctorRequest.objects.get().starts_at == at(10, day=wednesday)
    desk.post(url, {"date": MONDAY + timedelta(days=4), "ask": "1"})  # another wish: the older one is taken back
    assert sorted(DoctorRequest.objects.values_list("outcome", flat=True)) == ["", "withdrawn"]


def test_an_appointment_changed_meanwhile_or_a_time_taken_is_not_overwritten(doctor):
    a = book(patient(), at(10), doctor)
    moved = Appointment.objects.get(pk=a.pk)
    moved.starts_at = at(20)
    row = hours.ask(a.visit.person, doctor, moved, None, visit=a.visit)
    a.starts_at = at(11)
    services.save_appointment(a)  # another desk moved it inside the hours
    with pytest.raises(ValidationError, match="meanwhile"):
        hours.answer(row.pk, True, None, True)
    assert Appointment.objects.get().starts_at == at(11) and not DoctorRequest.objects.get().outcome
    first = hours.ask(patient("Besa"), doctor, wanted(at(21)), None)
    second = hours.ask(patient("Cela"), doctor, wanted(at(21, 15)), None)
    hours.answer(first.pk, True, None, True)
    with pytest.raises(ValidationError, match="overlaps"):
        hours.answer(second.pk, True, None, True)


def test_merging_patients_keeps_the_request_with_the_file_that_stays(doctor):
    keep, drop = patient("Arta"), patient("Arta")
    for p in (keep, drop):
        hours.ask(p, doctor, wanted(at(20)), None)
    merge(keep, drop)
    rows = DoctorRequest.objects.filter(person=keep)
    assert rows.count() == 2
    hours.answer(rows[0].pk, True, None, True)
    with pytest.raises(ValidationError):  # the same wish twice: booked once
        hours.answer(rows[1].pk, True, None, True)
    assert Appointment.objects.count() == 1


def test_owner_only_patients_stay_hidden(desk, doctor):
    row = hours.ask(patient("Fshehur", owner_only=True), doctor, wanted(at(20)), None)
    assert "Fshehur" not in desk.get(reverse("clinic:doctor_requests")).content.decode()
    assert desk.post(reverse("clinic:doctor_request_action", args=[row.pk]), {"action": "withdraw"}).status_code == 404


def test_the_doctors_email_never_names_the_patient_and_needs_live_sending(doctor, settings, django_capture_on_commit_callbacks):
    doctor.email = "doktor@example.test"
    doctor.save()
    with django_capture_on_commit_callbacks(execute=True):
        hours.ask(patient(), doctor, wanted(at(20)), None)
    assert not mail.outbox  # test copies send nothing
    settings.MESSAGES_LIVE = True
    with django_capture_on_commit_callbacks(execute=True):
        hours.ask(patient("Besa"), doctor, wanted(at(21), what="Implant"), None)
    letter = mail.outbox[0]
    assert letter.to == ["doktor@example.test"] and "21:00" in letter.subject
    assert not any(word in letter.subject + letter.body for word in ("Besa", "Sintetike", "Implant"))


# ---------- the pages ----------

def test_only_admins_set_hours_but_any_staff_add_an_absence(desk, django_user_model):
    doctor = Doctor.objects.create(name="I ri")
    assert desk.get(reverse("clinic:hours")).status_code == 403
    admin = Client()
    admin.force_login(django_user_model.objects.create_user("admin1", password="x" * 12, is_staff=True))
    url = reverse("clinic:hours") + f"?doctor={doctor.pk}"
    assert "Write both times" in admin.post(url, {"d0_from0": "09:00"}).content.decode()
    overlap = {"d0_from0": "09:00", "d0_to0": "13:00", "d0_from1": "12:00", "d0_to1": "19:00"}
    assert "Write both times" in admin.post(url, overlap).content.decode() and not doctor.hours.exists()
    good = {**overlap, "d0_from1": "15:00"}
    for _ in range(2):
        assert admin.post(url, good).status_code == 302
    assert [str(h) for h in doctor.hours.all()] == ["I ri · 1 · 09:00–13:00", "I ri · 1 · 15:00–19:00"]
    assert 'value="15:00"' in admin.get(url).content.decode()
    admin.post(url, {})
    assert not doctor.hours.exists()

    a = book(patient(), at(10), doctor)
    page = desk.post(reverse("clinic:absences"), {"doctor": doctor.pk, "first": MONDAY}, follow=True).content.decode()
    assert "Arta Sintetike" in page and "to move or cancel" in page
    a.refresh_from_db()
    assert a.status == "planned"  # never moved by itself
    assert "absent" in desk.get(reverse("visits:calendar") + f"?week={MONDAY}").content.decode()
    for bad in ({"last": MONDAY - timedelta(days=1)}, {"start": "10:00"}, {"start": "12:00", "end": "11:00"},
                {"last": MONDAY + timedelta(days=1), "start": "10:00", "end": "11:00"}):
        desk.post(reverse("clinic:absences"), {"doctor": doctor.pk, "first": MONDAY, **bad})
    assert Absence.objects.count() == 1
    desk.post(reverse("clinic:absence_remove", args=[Absence.objects.get().pk]))
    assert not Absence.objects.exists() and Absence.all_objects.count() == 1


# ---------- two desks at once ----------

def test_a_desk_moving_while_another_gives_the_visit_to_a_busy_doctor(doctor):
    """The mover's page still has the old doctor: without a fresh look the new doctor would be booked twice."""
    book(patient("Besa"), at(11), doctor)
    a = book(patient(), at(9), Doctor.objects.create(name="Tjetri"))
    stale = Appointment.objects.select_related("visit__doctor").get(pk=a.pk)
    a.visit.doctor = doctor
    services.save_visit(a.visit, [])  # free at 9: fine
    stale.starts_at = at(11)
    with pytest.raises(ValidationError, match="meanwhile"):
        services.save_appointment(stale)
    assert Appointment.objects.get(pk=a.pk).starts_at == at(9)


def together(*jobs):
    ready, results = threading.Barrier(len(jobs), timeout=20), []

    def run(job):
        try:
            ready.wait()
            job()
            results.append("saved")
        except ValidationError:
            results.append("refused")
        finally:
            connections.close_all()

    threads = [threading.Thread(target=run, args=(job,)) for job in jobs]
    for t in threads:
        t.start()
    for t in threads:
        t.join(30)
    return sorted(results)


@pytest.mark.django_db(transaction=True)
def test_desks_and_doctor_at_the_same_moment():
    doctor = working_doctor()
    people = [patient(n) for n in ("Ana", "Ena", "Ina")]
    assert together(*[lambda p=p: book(p, at(9), doctor) for p in people]) == ["refused", "refused", "saved"]
    # the same request sent by two desks is one; answered twice at once it books once
    rows = []
    assert together(*[lambda: rows.append(hours.ask(people[0], doctor, wanted(at(20)), None).pk)] * 2) == ["saved"] * 2
    assert DoctorRequest.objects.count() == 1
    assert together(*[lambda: hours.answer(rows[0], True, None, True)] * 2) == ["refused", "saved"]
    # two overlapping requests agreed at once: one appointment
    two = [hours.ask(p, doctor, wanted(at(21)), None).pk for p in people[1:]]
    assert together(*[lambda pk=pk: hours.answer(pk, True, None, True) for pk in two]) == ["refused", "saved"]
    assert Appointment.objects.filter(starts_at=at(21)).count() == 1


@pytest.mark.django_db(transaction=True)
def test_an_absence_and_a_booking_at_the_same_moment_are_never_both_silent(django_user_model):
    """Either the booking sees the absence and is refused, or the absence page lists the appointment."""
    doctor, user = working_doctor(), django_user_model.objects.create_user("reception", password="x" * 12)

    def away():
        client = Client()
        client.force_login(user)
        client.post(reverse("clinic:absences"), {"doctor": doctor.pk, "first": MONDAY})

    results = together(away, lambda: book(patient("Ana"), at(10), doctor))
    listed = len(hours.affected(Absence.objects.get()))
    assert (results, listed) in ((["refused", "saved"], 0), (["saved", "saved"], 1))
