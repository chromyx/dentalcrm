"""K1b (ROADMAP P2 → K1, ROADMAP_pilot_gates.md): one calendar without double bookings (doctor, chair, patient), two
desks at once, moving and cancelling; a patient list imported twice changes nothing and never joins people by a shared
phone or name alone; duplicates reviewed and merged by a person, keeping everything. Synthetic only, fixed dates."""

import threading
from datetime import date, datetime, timedelta
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connections
from django.urls import reverse
from django.utils import timezone, translation

from apps.accounts import privileges
from apps.audit.models import AuditLog
from apps.clinic.models import Chair, Doctor, ScanOrder
from apps.core.models import ExchangeRate
from apps.documents.models import Document
from apps.finance import ledger
from apps.finance.models import Payment
from apps.people.models import ImportRow, NotDuplicate, Person
from apps.people.services import make_patient, merge
from apps.visits import services
from apps.visits.models import Appointment, TreatmentPlan, Visit

pytestmark = pytest.mark.django_db
D = Decimal
DAY = date(2026, 3, 10)


@pytest.fixture(autouse=True)
def english():
    with translation.override("en"):
        yield


def at(hour, minute=0, day=DAY):
    return timezone.make_aware(datetime.combine(day, datetime.min.time()) + timedelta(hours=hour, minutes=minute))


def patient(first="Arta", last="Sintetike", **extra):
    p = Person.objects.create(first_name=first, last_name=last, **extra)
    make_patient(p)
    return p


@pytest.fixture
def gelda():
    return Doctor.objects.create(name="Gelda Sintetike")


def book(person, start, doctor=None, minutes=60, chair=None):
    return services.book(person, Appointment(starts_at=start, duration_minutes=minutes, chair=chair), doctor)


# ---------- the calendar ----------

def test_a_doctor_chair_or_patient_is_never_booked_twice(gelda):
    a, b, c = patient(), patient("Besa"), patient("Cela")
    chair = Chair.objects.create(name="Karrigia 1")
    book(a, at(10), gelda, chair=chair)
    with pytest.raises(ValidationError, match="the doctor"):
        book(b, at(10, 30), gelda)  # the same doctor, overlapping
    with pytest.raises(ValidationError, match="the chair"):
        book(b, at(10, 30), Doctor.objects.create(name="Other"), chair=chair)  # the same chair, another doctor
    with pytest.raises(ValidationError, match="the patient"):
        book(a, at(10, 15))  # the same patient, no doctor
    book(c, at(11), gelda, chair=chair)  # right after: free
    book(b, at(10, 30), Doctor.objects.create(name="Third"))  # another doctor, another chair: free
    assert Appointment.objects.count() == 3 and Visit.objects.count() == 3  # a refused booking left no visit


def test_cancelling_frees_the_time_and_planning_it_again_is_checked(gelda, client, django_user_model):
    a, b = patient(), patient("Besa")
    first = Appointment.objects.get(visit=book(a, at(10), gelda))
    client.force_login(django_user_model.objects.create_user("reception", password="x" * 12))
    status = reverse("visits:appointment_status", args=[first.pk])
    client.post(status, {"status": "cancelled"})
    book(b, at(10), gelda)  # the freed time
    client.post(status, {"status": "planned"})  # back on the calendar: now it would clash
    assert Appointment.objects.get(pk=first.pk).status == "cancelled"
    client.post(status, {"status": "cancelled"})  # twice: nothing changes
    assert AuditLog.objects.filter(content_type__model="appointment", object_id=str(first.pk)).exists()


def test_moving_into_a_clash_is_refused_with_the_reason(gelda, client, django_user_model):
    a, b = patient(), patient("Besa")
    book(a, at(10, day=DAY + timedelta(days=1)), gelda)
    mine = Appointment.objects.get(visit=book(b, at(10), gelda))
    client.force_login(django_user_model.objects.create_user("reception", password="x" * 12))
    url = reverse("visits:appointment_move", args=[mine.pk])
    refused = client.post(url, {"date": str(DAY + timedelta(days=1))})
    assert refused.status_code == 409 and "overlaps" in refused.content.decode()
    assert Appointment.objects.get(pk=mine.pk).starts_at == at(10)
    assert client.post(url, {"date": str(DAY + timedelta(days=2))}).status_code == 204


def test_a_page_opened_before_another_desk_changed_it_saves_nothing(gelda, client, django_user_model):
    mine = Appointment.objects.get(visit=book(patient(), at(10), gelda))
    client.force_login(django_user_model.objects.create_user("reception", password="x" * 12))
    url = reverse("visits:appointment_edit", args=[mine.pk])
    old_page = client.get(url).context["version"]
    data = {"starts_at": "2026-03-10T12:00", "duration_minutes": 30, "status": "planned", "what": "", "notes": ""}
    assert client.post(url, {**data, "version": old_page}).status_code == 302  # desk 1
    refused = client.post(url, {**data, "starts_at": "2026-03-10T15:00", "version": old_page})  # desk 2, older page
    assert "changed this appointment meanwhile" in refused.content.decode()
    assert timezone.localtime(Appointment.objects.get(pk=mine.pk).starts_at).hour == 12


@pytest.mark.django_db(transaction=True)
def test_two_desks_booking_the_same_time_at_once_save_one():
    doctor = Doctor.objects.create(name="Paralel")
    people = [patient("Ana"), patient("Ena")]
    ready, results = threading.Barrier(2, timeout=20), []

    def desk(person):
        try:
            ready.wait()  # together, before the calendar's locks
            book(person, at(9), doctor)
            results.append("saved")
        except ValidationError:
            results.append("refused")
        finally:
            connections.close_all()

    threads = [threading.Thread(target=desk, args=(p,)) for p in people]
    for t in threads:
        t.start()
    for t in threads:
        t.join(30)
    assert sorted(results) == ["refused", "saved"]
    assert Appointment.objects.count() == 1 and Visit.objects.count() == 1


def test_klinikas_next_appointment_never_double_books(gelda):
    from apps.clinic.services import record_visit

    book(patient("Besa"), at(10, day=DAY + timedelta(days=7)), gelda)
    arta = patient()
    with pytest.raises(ValidationError):
        record_visit(arta, rows=[{"name": "Kontroll", "unit_price": None}], doctor=gelda, date=DAY, currency="ALL",
                     next_at=at(10, 30, DAY + timedelta(days=7)))
    assert not Visit.objects.filter(person=arta).exists()  # all or nothing


# ---------- import ----------

def test_giving_a_visit_to_a_busy_doctor_is_refused(gelda):
    """K1b gap closed: changing the visit's doctor (visit page) checks that doctor's planned appointments too."""
    a, b = patient(), patient("Besa")
    other = Doctor.objects.create(name="Other")
    book(a, at(10), gelda)
    visit = book(b, at(10, 30), other)  # free under the other doctor
    visit.doctor = gelda
    with pytest.raises(ValidationError, match="the doctor"):
        services.save_visit(visit, [])
    assert Visit.objects.get(pk=visit.pk).doctor == other  # nothing saved
    Appointment.objects.filter(visit=visit).update(status=Appointment.Status.CANCELLED)
    visit.doctor = gelda
    services.save_visit(visit, [])  # a cancelled appointment holds no time
    assert Visit.objects.get(pk=visit.pk).doctor == gelda


def upload(text):
    return SimpleUploadedFile("list.csv", text.encode())


@pytest.fixture
def owner(client, django_user_model):
    client.force_login(django_user_model.objects.create_superuser("owner", password="x" * 12))
    return client


def test_a_list_imported_twice_changes_nothing_and_a_family_phone_waits(owner):
    mother = patient("Drita", "Kola", phone="+355691234567")
    csv = ("first name;last name;phone;date of birth\n"
           "Ilir;Kola;+355691234567;01.02.2010\n"  # the same family phone: waits
           "Teuta;Lika;0691234568;03.04.1990\n")  # nobody like her: new
    url = reverse("people:patient_import")
    for _ in range(2):
        owner.post(url, {"file": upload(csv), "apply": "1"})
    assert Person.objects.filter(first_name="Teuta").count() == 1 and not Person.objects.filter(first_name="Ilir").exists()
    row = ImportRow.objects.get(status="review")
    assert (row.reason, ImportRow.objects.count()) == ("phone", 2)
    page = owner.get(reverse("people:duplicates")).content.decode()
    assert "Ilir" in page and f"same:{mother.pk}" in page
    owner.post(reverse("people:duplicates"), {"row": row.pk, "choice": "create"})  # a person decided: another patient
    ilir = Person.objects.get(first_name="Ilir")
    assert ilir.pk != mother.pk and ilir.phone == "+355691234567" and ilir.is_patient
    owner.post(url, {"file": upload(csv), "apply": "1"})
    assert Person.objects.count() == 3 and ImportRow.objects.count() == 2


def test_only_name_and_birth_date_or_email_is_the_same_patient(owner):
    known = patient("Arben", "Hoxha", date_of_birth=date(1980, 5, 6))
    namesake = patient("Besnik", "Dema")
    csv = ("first name;last name;phone;email;date of birth;allergies\n"
           "Arben;Hoxha;0691110000;;06.05.1980;Latex\n"  # same name and date of birth: the same patient
           "Besnik;Dema;0692220000;;;\n")  # only the name: waits
    owner.post(reverse("people:patient_import"), {"file": upload(csv), "apply": "1"})
    known.refresh_from_db()
    assert known.allergies == "Latex" and known.phone == "+355691110000"  # empty fields filled in
    assert ImportRow.objects.get(status="matched").person == known
    assert ImportRow.objects.get(status="review").reason == "name" and Person.objects.filter(first_name="Besnik").count() == 1
    owner.post(reverse("people:duplicates"), {"row": ImportRow.objects.get(status="review").pk,
                                              "choice": f"same:{namesake.pk}"})
    namesake.refresh_from_db()
    assert namesake.phone == "+355692220000" and ImportRow.objects.get(person=namesake).status == "linked"


def test_import_rows_are_the_owners(client, django_user_model):
    patient("Drita", "Kola", phone="+355691234567")
    from apps.people import importer

    importer.import_rows([(2, {"first_name": "Ilir", "last_name": "Kola", "phone": "+355691234567", "email": "",
                               "address": "", "note": "", "date_of_birth": None, "allergies": "", "balance": None,
                               "currency": "ALL"}, [])])
    row = ImportRow.objects.get()
    client.force_login(django_user_model.objects.create_user("admin", password="x" * 12, is_staff=True))
    assert "Ilir" not in client.get(reverse("people:duplicates")).content.decode()
    client.post(reverse("people:duplicates"), {"row": row.pk, "choice": "create"})
    assert ImportRow.objects.get().status == "review" and not Person.objects.filter(first_name="Ilir").exists()


@pytest.mark.django_db(transaction=True)
def test_the_same_list_imported_by_two_desks_at_once_creates_each_patient_once():
    from apps.people import importer

    rows = [(n, {"first_name": name, "last_name": "Paralele", "phone": "", "email": "", "address": "", "note": "",
                 "date_of_birth": None, "allergies": "", "balance": None, "currency": "ALL"}, [])
            for n, name in enumerate(("Ana", "Ena", "Ina"), start=2)]
    ready, errors = threading.Barrier(2, timeout=20), []

    def desk():
        try:
            ready.wait()
            importer.import_rows(rows)
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)
        finally:
            connections.close_all()

    threads = [threading.Thread(target=desk) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(30)
    assert not errors and Person.objects.count() == 3 and ImportRow.objects.count() == 3


# ---------- duplicates and merge ----------

def test_the_duplicates_page_suggests_never_joins_and_hides_owner_only(client, django_user_model):
    a = patient("Drita", "Kola", phone="+355691234567")
    b = patient("Ilir", "Kola", phone="+355691234567")
    hidden = patient("Drita", "Kola", owner_only=True)
    admin = django_user_model.objects.create_user("admin", password="x" * 12, is_staff=True)
    privileges.grant(admin, ["merge"])  # ID9: what every Admin had before accounts 0004
    client.force_login(admin)
    url = reverse("people:duplicates")
    page = client.get(url).content.decode()
    assert f"?other={b.pk}" in page and f"?other={hidden.pk}" not in page and "same phone" in page
    client.post(url, {"action": "different", "first": b.pk, "second": a.pk})
    assert NotDuplicate.objects.filter(first=a, second=b).exists() and f"?other={b.pk}" not in client.get(url).content.decode()
    assert client.post(url, {"action": "different", "first": a.pk, "second": hidden.pk}).status_code == 404
    assert Person.objects.filter(merged_into__isnull=False).count() == 0


def test_merge_keeps_everything_of_both_files(gelda, django_user_model, settings, tmp_path):
    settings.MEDIA_ROOT = str(tmp_path)
    ExchangeRate.objects.create(all_per_eur=D("100"))
    owner = django_user_model.objects.create_superuser("owner", password="x" * 12)
    keep, drop = patient(phone="+355691234567"), patient(phone="+355691234567", owner_only=True)
    visit = Visit.objects.create(person=drop, number=1, status=Visit.Status.DONE, date=DAY, doctor=gelda, currency="EUR")
    Appointment.objects.create(visit=visit, starts_at=at(10))
    TreatmentPlan.objects.create(person=drop, title="Implants")
    ScanOrder.objects.create(code="AAA-ABCDEFGH-K", person=drop, visit=visit, doctor=gelda)
    from apps.documents.services import store

    from weasyprint import HTML

    store(drop, SimpleUploadedFile("x.pdf", HTML(string="<p>Sintetik</p>").write_pdf()), Document.Folder.MEDICAL)
    ledger.post(drop, D("200"), "EUR", date=DAY)  # credit in euros
    ledger.post(keep, D("5000"), "ALL", date=DAY)  # credit in lek
    ledger.close_day(DAY, {"ALL": D("5000"), "EUR": D("200")}, user=owner)  # both on a closed day
    before = {cur: ledger.credit(keep).get(cur, 0) + ledger.credit(drop).get(cur, 0) for cur in ("EUR", "ALL")}
    merge(keep, drop, owner)
    keep.refresh_from_db()
    drop = Person.all_objects.get(pk=drop.pk)
    assert drop.merged_into == keep and drop.archived_at and keep.owner_only  # Owner-only stays the Owner's
    assert ledger.credit(keep) == before and Payment.objects.filter(person=keep).count() == 2
    v = Visit.objects.get(pk=visit.pk)
    assert (v.person, v.doctor, v.appointments.count()) == (keep, gelda, 1)  # the doctor of the work is unchanged
    assert TreatmentPlan.objects.get().person == keep and ScanOrder.objects.get().person == keep
    assert Document.objects.get().person == keep
    assert AuditLog.objects.filter(object_id=str(keep.pk), changes__has_key="merged").exists()
    with pytest.raises(ValidationError):
        merge(keep, drop, owner)  # once only


def test_an_admin_cannot_merge_an_owner_only_file(client, django_user_model):
    a, hidden = patient(), patient(owner_only=True)
    admin = django_user_model.objects.create_user("admin", password="x" * 12, is_staff=True)
    privileges.grant(admin, ["merge"])
    client.force_login(admin)
    assert client.post(reverse("people:merge", args=[a.pk]), {"other": hidden.pk}).status_code == 404
    assert Person.objects.get(pk=hidden.pk).merged_into is None


@pytest.mark.django_db(transaction=True)
def test_two_opposite_merges_at_once_keep_one_file():
    a, b = patient("Ana"), patient("Ana")
    Visit.objects.create(person=a, number=1)
    Visit.objects.create(person=b, number=1)
    ready, results = threading.Barrier(2, timeout=20), []

    def desk(keep, drop):
        try:
            ready.wait()  # together, before the patients' locks
            merge(Person.objects.get(pk=keep.pk), Person.objects.get(pk=drop.pk))
            results.append("merged")
        except ValidationError:
            results.append("refused")
        finally:
            connections.close_all()

    threads = [threading.Thread(target=desk, args=pair) for pair in ((a, b), (b, a))]
    for t in threads:
        t.start()
    for t in threads:
        t.join(30)
    assert sorted(results) == ["merged", "refused"]
    survivor = Person.objects.get()
    assert Visit.objects.filter(person=survivor).count() == 2  # nothing lost


# ---------- merge never double-books one patient (Codex's check, review_k1b_n1.py) ----------

def test_merging_two_files_with_overlapping_appointments_is_refused_and_changes_nothing(gelda):
    keep, drop = patient(), patient(phone="+355691110001")
    mine = Appointment.objects.get(visit=book(keep, at(9)))
    theirs = Appointment.objects.get(visit=book(drop, at(9, 15), gelda))
    with pytest.raises(ValidationError, match="Cancel or move one of them") as refused:
        merge(keep, drop)
    assert "10.03 09:15 / 09:00" in str(refused.value)
    drop.refresh_from_db()
    assert not drop.merged_into_id and not drop.is_archived  # both records kept as they were
    assert Appointment.objects.get(pk=mine.pk).visit.person == keep
    assert Appointment.objects.get(pk=theirs.pk).visit.person == drop
    theirs.status = Appointment.Status.CANCELLED  # the staff action the message asks for
    services.save_appointment(theirs)
    merge(keep, drop)
    assert Appointment.objects.filter(visit__person=keep, status=Appointment.Status.PLANNED).count() == 1


def test_adjacent_or_cancelled_appointments_do_not_stop_a_merge():
    keep, drop = patient(), patient(phone="+355691110001")
    book(keep, at(9))
    book(drop, at(10))  # right after
    cancelled = Appointment.objects.get(visit=book(drop, at(14)))
    cancelled.status = Appointment.Status.CANCELLED
    services.save_appointment(cancelled)
    book(keep, at(14, 30))  # over the cancelled one
    merge(keep, drop)
    assert Appointment.objects.filter(visit__person=keep).count() == 4


def test_a_desk_that_waited_on_a_file_merged_meanwhile_saves_nothing():
    keep, drop = patient(), patient(phone="+355691110001")
    merge(keep, drop)
    with pytest.raises(ValidationError, match="merged into another one"):
        book(Person.all_objects.get(pk=drop.pk), at(11))
    assert not Appointment.objects.exists() and not Visit.objects.exists()


@pytest.mark.django_db(transaction=True)
def test_booking_and_merging_at_the_same_moment_never_double_book():
    for round_ in range(3):  # the two orders the locks allow, several times
        keep, drop = patient(f"K{round_}"), patient(f"D{round_}", phone=f"+35569111000{round_}")
        book(drop, at(9, day=DAY + timedelta(days=round_)))
        ready, results = threading.Barrier(2, timeout=20), []

        def desk(job):
            try:
                ready.wait()
                job()
                results.append("done")
            except ValidationError:
                results.append("refused")
            finally:
                connections.close_all()

        jobs = (lambda: book(Person.objects.get(pk=keep.pk), at(9, 15, day=DAY + timedelta(days=round_))),
                lambda: merge(Person.objects.get(pk=keep.pk), Person.objects.get(pk=drop.pk)))
        threads = [threading.Thread(target=desk, args=(job,)) for job in jobs]
        for t in threads:
            t.start()
        for t in threads:
            t.join(30)
        assert sorted(results) == ["done", "refused"]  # either the booking or the merge, never both
        planned = Appointment.objects.filter(visit__person=keep, status=Appointment.Status.PLANNED)
        assert planned.count() == 1
