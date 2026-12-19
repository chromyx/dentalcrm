"""Q1 (docs/kartela/ROADMAP.md Q1–R1, ../ROADMAP_pilot_gates.md, ../KARTELA_COMPETITIVE_ROADMAP.md Q1): one synthetic
clinic shift run end to end in one database, so the modules are checked against each other, not only one by one:
booking clash, shared phone, the €1,000 plan with €100 net due, lab bill and scan delivered twice, reminders moved and
cancelled, EUR and ALL cash close, then a backup restored into a fresh, separately named database and reconciled.
Plus the role matrix with denied actions, private documents and session expiry. Synthetic data only; the messaging
provider is the in-memory test one (MESSAGES_LIVE is off), the lab e-mails are built in the test."""

import hashlib
import uuid
from datetime import datetime, time, timedelta
from decimal import Decimal
from email.message import EmailMessage

import psycopg
import pytest
from django.contrib.sessions.models import Session
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.urls import reverse
from django.utils import timezone, translation
from weasyprint import HTML

from apps.accounts import privileges
from apps.audit.models import AuditLog
from apps.backups import service as backups
from apps.clinic import messaging, providers, scans
from apps.clinic.lab import file_message
from apps.clinic.models import Chair, Doctor, LabMailbox, Message, MessagingSettings
from apps.core.models import ClinicSettings, ExchangeRate
from apps.documents.models import Document
from apps.documents.services import store
from apps.finance import ledger, services as finance
from apps.finance.models import BillIntake, ClinicCost, DayClose, Expense, Payment, SupplierInvoice
from apps.people.models import ImportRow, Person
from apps.people.services import add_follow_up, make_patient, merge
from apps.visits import services as visits
from apps.visits.models import Appointment, Visit, VisitItem

pytestmark = pytest.mark.django_db
D = Decimal
PHONE = "+355691234567"  # one family phone shared by several patients
PDF = HTML(string="<p>Q1 sintetik</p>").write_pdf()
BILL = ("Laboratori Sintetik\nKlienti: Klinika Sintetike NIPT K00000000A\nFatura nr 2026/14\nData 31.03.2026\n"
        "Monedha EUR\n05.03.2026 Arta kurore J-101 80,00\n09.03.2026 Ben urë J-102 40,00\nTotali 120,00")


@pytest.fixture(autouse=True)
def synthetic(settings, tmp_path):
    settings.MEDIA_ROOT = str(tmp_path)
    settings.MESSAGES_LIVE = False  # never a real provider, whatever the environment says
    providers.TEST_SENT.clear()
    providers.TEST_SCRIPT.clear()
    with translation.override("en"):
        yield
    providers.TEST_SENT.clear()


def patient(first, last="Sintetike", **extra):
    p = Person.objects.create(first_name=first, last_name=last, **extra)
    make_patient(p)
    return p


def mail(sender, subject, message_id, attachment, name, header):
    msg = EmailMessage()
    msg["From"], msg["Subject"], msg["Message-ID"] = sender, subject, message_id
    msg["Authentication-Results"] = f"mx.example.com; dkim=pass; spf=pass; dmarc=pass header.from={header}"
    msg.set_content("Attached.")
    msg.add_attachment(attachment, maintype="application", subtype="pdf", filename=name)
    return msg.as_bytes()


def bill(message_id):
    return mail("bills@lab.example", "Fatura 2026/14", message_id, HTML(string=f"<pre>{BILL}</pre>").write_pdf(),
                "fatura.pdf", "lab.example")


def scan(code, message_id):
    return mail("scan@lab.example", f"Arta Sintetike {PHONE} {code}", message_id, PDF, "ceph.pdf", "lab.example")


def paid_by_currency(rows):
    out = {}
    for currency, amount in rows:
        out[currency] = out.get(currency, D(0)) + amount
    return out


# ---------- the shift ----------

@pytest.mark.django_db(transaction=True)  # pg_dump reads committed rows: the restore at the end needs them
def test_one_synthetic_clinic_shift_then_restore_into_a_fresh_database(client, django_user_model, tmp_path):
    today = timezone.localdate()
    now = timezone.make_aware(datetime.combine(today + timedelta(days=1), time(10)))  # tomorrow 10:00: messaging
    slot = now + timedelta(days=2)  # the appointments, after tomorrow
    ExchangeRate.objects.create(all_per_eur=D("100"))
    clinic = ClinicSettings.get()
    clinic.phone, clinic.tax_id = "+355 4 000 0000", "K00000000A"
    clinic.save()
    box = LabMailbox.get()
    box.senders, box.scan_prefix, box.trusted_receiver = "scan@lab.example", "AAA", "mx.example.com"
    box.bill_senders, box.bill_supplier = "bills@lab.example", "Laboratori Sintetik"
    box.save()
    config = MessagingSettings.get()
    config.active = config.whatsapp = config.sms = True
    config.save()
    owner = django_user_model.objects.create_superuser("q1owner", password="x" * 12)
    admin = django_user_model.objects.create_user("q1admin", password="x" * 12, is_staff=True)
    reception = django_user_model.objects.create_user("q1desk", password="x" * 12)
    gelda = Doctor.objects.create(name="Gelda Sintetike", user=django_user_model.objects.create_user("q1dr", password="x" * 12))
    chair = Chair.objects.create(name="Karrigia 1")

    # 1. Two people share a phone; a namesake exists; an Owner-only patient is kept apart.
    arta = patient("Arta", phone=PHONE, consent_whatsapp=True)
    besa = patient("Besa", phone=PHONE, consent_whatsapp=True)
    twin = patient("Arta", phone=PHONE)  # the same name and phone, another person
    vip = patient("Vip", "Owner", owner_only=True, phone="+355690000001", consent_whatsapp=True)
    client.force_login(reception)
    found = client.get(reverse("people:search"), {"q": "Sintetike"}).content.decode()
    assert "Owner" not in client.get(reverse("people:search"), {"q": "Vip"}).content.decode()
    assert found.count(f"/people/{arta.pk}/") >= 1 and found.count(f"/people/{twin.pk}/") >= 1  # both charts, apart

    # 2. Two desks book the same doctor and chair; the second sees why and books the next slot from the chart.
    chart = client.get(reverse("people:detail", args=[besa.pk]), {"tab": "visits"}).content.decode()
    book_url = f"{reverse('visits:book')}?person={besa.pk}"
    assert book_url.replace("&", "&amp;") in chart or book_url in chart, "the chart offers booking without a search"
    visits.book(arta, Appointment(starts_at=slot, duration_minutes=60, chair=chair), gelda)
    form = {"doctor": gelda.pk, "chair": chair.pk, "duration_minutes": 60,
            "starts_at": timezone.localtime(slot + timedelta(minutes=30)).strftime("%Y-%m-%dT%H:%M")}
    clash = client.post(book_url + f"&date={slot.date():%Y-%m-%d}", form)
    assert clash.status_code == 200 and "overlaps another planned appointment" in clash.content.decode() and Appointment.objects.count() == 1
    form["starts_at"] = timezone.localtime(slot + timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M")  # adjacent slot
    assert client.post(book_url + f"&date={slot.date():%Y-%m-%d}", form).status_code == 302  # nothing retyped
    assert Appointment.objects.count() == 2
    besa_appointment = Appointment.objects.get(visit__person=besa)

    # 3. An imported list never joins the shared phone or the namesake by itself.
    client.force_login(owner)
    csv = "first name;last name;phone\nArta;Sintetike;+355691234567\nDrin;Sintetike;+355691234567\n"
    for _ in range(2):  # imported twice
        client.post(reverse("people:patient_import"),
                    {"file": SimpleUploadedFile("list.csv", csv.encode()), "apply": "1"})
    assert Person.objects.filter(first_name="Arta").count() == 2 and not Person.objects.filter(first_name="Drin").exists()
    assert ImportRow.objects.filter(status="review").count() == 2  # waiting for a person, with the reason

    # 4. The €1,000 plan in two phases: €600 done, €400 planned, €500 collected (answer lost, sent again).
    plan = visits.new_treatment_plan(arta, "Implants", "Phase 1\nPhase 2")
    one, two = plan.phases.all()
    done = Visit.objects.create(person=arta, number=10, status=Visit.Status.DONE, date=today, doctor=gelda,
                                pricing=Visit.Pricing.CONFIRMED, currency="EUR")
    VisitItem.objects.create(visit=done, name="Implant 1", unit_price=D("600"))
    later = Visit.objects.create(person=arta, number=11, status=Visit.Status.PROJECTED, date=today + timedelta(days=30),
                                 pricing=Visit.Pricing.CONFIRMED, currency="EUR")
    VisitItem.objects.create(visit=later, name="Implant 2", unit_price=D("400"))
    visits.link_visit(one, done.pk), visits.link_visit(two, later.pk)
    first = ledger.post(arta, D("500"), "EUR", visit=done, request_key="q1-desk-500")
    assert ledger.post(arta, D("500"), "EUR", visit=done, request_key="q1-desk-500") == first  # the retry: one payment
    eur = ledger.balances(arta)["EUR"]
    assert (eur["total"], eur["paid"], eur["remaining"], eur["planned"]) == (D("600"), D("500"), D("100"), D("400"))
    assert ledger.owed(arta) == {"EUR": D("100")}  # €100 collectible now, the €400 only planned
    add_follow_up(arta, (now + timedelta(days=1)).date(), reason="rest", rule_key=f"klinika-pay:{done.pk}")
    messaging.run(now - timedelta(hours=2))  # 08:00: before the sending hours, planned only
    reminder = Message.objects.get(kind="payment")
    assert reminder.status == Message.Status.PENDING and messaging.debt(reminder.follow_up) == (D("100"), "EUR")
    ledger.post(arta, D("100"), "EUR")  # €100 paid ahead, not on a visit: credit
    assert ledger.credit(arta) == {"EUR": D("100")} and ledger.owed(arta) == {}  # net due 0, no payment invented
    messaging.run(now - timedelta(hours=1))
    reminder.refresh_from_db()
    assert (reminder.status, reminder.reason) == (Message.Status.CANCELLED, Message.Reason.PAID)
    assert messaging.debt(reminder.follow_up) == (D("0"), "EUR")  # the net reminder amount is 0
    assert Payment.objects.filter(person=arta).count() == 2

    # 5. Lab: the bill for an €80 known job and a €40 new one arrives twice; paid by transfer, the drawer never moves.
    job = Expense.objects.create(person=arta, category="lab", amount=D("80"), currency="EUR", date=today,
                                 supplier="Laboratori Sintetik", reference="J-101", doctor=gelda,
                                 job_status=Expense.Job.ORDERED, status=Expense.Status.PLANNED)
    saved = file_message(bill("<q1-bill@lab>"))
    assert saved.status == BillIntake.Status.SAVED
    assert file_message(bill("<q1-bill@lab>")) is None  # the same e-mail again
    assert file_message(bill("<q1-bill-resent@lab>")).status == BillIntake.Status.DUPLICATE
    invoice = SupplierInvoice.objects.get()
    job.refresh_from_db()
    assert job.invoice == invoice and ClinicCost.objects.get().amount == D("40")
    assert finance.cost_report(None, None)["owed"] == [{"supplier": "Laboratori Sintetik", "currency": "EUR",
                                                         "amount": D("120")}]
    from apps.finance import lab_bill

    assert lab_bill.pay(invoice, "transfer", today) == 2
    drawer = ledger.day_totals(today)["EUR"]
    assert finance.cost_report(None, None)["owed"] == [] and (drawer["expenses"], drawer["cash_in"]) == (0, D("600"))

    # 6. A scan ordered for Arta's booked visit arrives twice; her namesake's chart never changes.
    booked = Appointment.objects.get(visit__person=arta).visit
    order = scans.new_order(booked, gelda)
    filed = file_message(scan(order.code, "<q1-scan@lab>"))
    assert filed.status == "filed" and file_message(scan(order.code, "<q1-scan@lab>")) is None
    assert file_message(scan(order.code, "<q1-scan-resent@lab>")).status == "review"
    doc = Document.objects.get(person=arta)
    assert doc.visit == booked and doc.sha256 == hashlib.sha256(PDF).hexdigest()
    assert not Document.objects.filter(person=twin).exists()

    # 7. Reminders: confirmations go once; Besa's time moves, then she cancels; Arta withdraws consent.
    messaging.run(now)
    besa_appointment.starts_at += timedelta(hours=2)
    visits.save_appointment(besa_appointment)
    messaging.run(now + timedelta(minutes=5))
    besa_appointment.status = Appointment.Status.CANCELLED
    visits.save_appointment(besa_appointment)
    arta.consent_whatsapp = False
    arta.save()
    for minutes in (10, 15):
        messaging.run(now + timedelta(minutes=minutes))
    for hours in range(0, 72, 2):  # the rest of the days up to the appointments
        messaging.run(now + timedelta(hours=hours))
    keys = [m["key"] for m in providers.TEST_SENT]
    assert len(keys) == len(set(keys)), "a deadline was sent twice"
    assert not Message.objects.filter(status=Message.Status.PENDING).exists()
    reminders = Message.objects.filter(kind="reminder", status__in=[Message.Status.SENT, Message.Status.DELIVERED])
    assert not reminders.filter(person=besa).exists()  # moved, then cancelled: no reminder ever left
    assert not reminders.filter(person=arta).exists()  # consent withdrawn before the reminder time

    # 8. A desk typed one patient twice: the Owner merges, nothing is lost.
    ilir = patient("Ilir", "Kola", phone="+355692220000")
    again = patient("Ilir", "Kola", phone="+355692220000")
    ledger.post(again, D("50"), "EUR")
    merge(ilir, again, owner)
    assert ledger.credit(ilir) == {"EUR": D("50")}
    assert AuditLog.objects.filter(object_id=str(ilir.pk), changes__has_key="merged").exists()

    # 9. Cash in lek, then the close: EUR and ALL each on its own, card outside the drawer.
    yesterday = today - timedelta(days=1)
    ledger.close_day(yesterday, {"ALL": D("10000"), "EUR": D("0")}, user=owner, note="float in the drawer")
    dritan, erion = patient("Dritan"), patient("Erion")
    deposit = ledger.post(dritan, D("85000"), "ALL")
    ledger.post(erion, D("32000"), "ALL", method=Payment.Method.CARD)
    with pytest.raises(ValidationError):
        ledger.return_credit(deposit, D("12000"), user=reception, note="changed plans")  # only with the privilege
    privileges.grant(admin, ["refunds"])  # ID9: what every Admin had before accounts 0004
    ledger.return_credit(deposit, D("12000"), user=admin, note="changed plans")
    counted = {"ALL": D("82500"), "EUR": D("650")}  # €500 + €100 + €50 in cash
    with pytest.raises(ValidationError):
        ledger.close_day(today, counted, user=owner)  # a difference needs its reason
    close = ledger.close_day(today, counted, user=owner, note="500 lek short, counted twice")
    lek, euro = close.totals["ALL"], close.totals["EUR"]
    assert (D(lek["opening"]), D(lek["expected"]), D(lek["difference"]), D(lek["card"])) == (
        D("10000"), D("83000"), D("-500"), D("32000"))
    assert (D(euro["expected"]), D(euro["difference"])) == (D("650"), D("0"))
    with pytest.raises(ValidationError):
        ledger.post(arta, D("1"), "EUR", date=today)  # a closed day never changes

    # 10. End of shift: back up, restore into a new database that did not exist, reconcile, drop it again.
    run = backups.run_backup("manual")
    assert run.status == "ok", run.error
    live = connection.settings_dict
    fresh = f"q1_restore_{uuid.uuid4().hex[:12]}"
    with psycopg.connect(backups._admin_dsn(live, "postgres"), autocommit=True) as admin_db:
        admin_db.execute(f'CREATE DATABASE "{fresh}"')  # fails if the name exists: nothing is ever overwritten
    try:
        backups.restore(run, {**live, "NAME": fresh}, media_dir=tmp_path / "restored")  # checks every fingerprint
        for d in Document.all_objects.all():
            assert hashlib.sha256((tmp_path / "restored" / d.file.name).read_bytes()).hexdigest() == d.sha256
        with psycopg.connect(backups._admin_dsn(live, fresh)) as restored:
            def one(sql):
                return restored.execute(sql).fetchall()

            assert one("SELECT count(*) FROM people_person")[0][0] == Person.all_objects.count()
            assert one("SELECT count(*) FROM finance_payment")[0][0] == Payment.objects.count()
            sums = paid_by_currency(one("SELECT currency, amount FROM finance_payment WHERE status = 'paid'"))
            live_sums = paid_by_currency(Payment.objects.filter(status="paid").values_list("currency", "amount"))
            assert sums == live_sums
            assert sorted(r[0] for r in one("SELECT sha256 FROM documents_document")) == sorted(
                Document.all_objects.values_list("sha256", flat=True))
            assert sorted(one("SELECT key, status FROM clinic_message")) == sorted(
                Message.objects.values_list("key", "status"))  # sent ones stay sent: a restored copy never resends
            assert one("SELECT count(*) FROM finance_dayclose")[0][0] == DayClose.objects.count() == 2
    finally:
        with psycopg.connect(backups._admin_dsn(live, "postgres"), autocommit=True) as admin_db:
            admin_db.execute(f'DROP DATABASE IF EXISTS "{fresh}" WITH (FORCE)')


# ---------- roles: what each one opens, and what is refused ----------

OPEN, DENIED, ASK_ADMIN, LOGIN = 200, 404, 403, 302
PAGES = {  # observed on 67707da with the probe, then fixed here: owner, admin, staff (desk and a doctor login)
    "clinic:home": (OPEN, OPEN, OPEN), "people:patient_list": (OPEN, OPEN, OPEN), "visits:calendar": (OPEN, OPEN, OPEN),
    "visits:book": (OPEN, OPEN, OPEN), "quotations:list": (OPEN, OPEN, OPEN), "clinic:messages": (OPEN, OPEN, OPEN),
    "catalogue:services": (OPEN, OPEN, OPEN), "finance:mine": (OPEN, OPEN, OPEN),
    "people:lead_board": (OPEN, OPEN, ASK_ADMIN), "people:duplicates": (OPEN, OPEN, ASK_ADMIN),
    "finance:received": (OPEN, OPEN, ASK_ADMIN), "finance:costs": (OPEN, OPEN, ASK_ADMIN),
    "finance:doctors": (OPEN, OPEN, ASK_ADMIN), "finance:day_close": (OPEN, OPEN, ASK_ADMIN),
    "finance:bills_received": (OPEN, OPEN, ASK_ADMIN), "clinic:scans": (OPEN, OPEN, ASK_ADMIN),
    "audit:history": (OPEN, OPEN, ASK_ADMIN), "marketing:campaigns": (OPEN, OPEN, ASK_ADMIN),
    "core:settings": (OPEN, OPEN, DENIED), "clinic:doctors": (OPEN, OPEN, DENIED), "catalogue:texts": (OPEN, OPEN, DENIED),
    "people:patient_import": (OPEN, DENIED, DENIED), "finance:agreements": (OPEN, DENIED, DENIED),
    "finance:obligations": (OPEN, DENIED, DENIED), "clinic:messaging": (OPEN, DENIED, DENIED),
    "clinic:whatsapp": (OPEN, DENIED, DENIED), "clinic:lab": (OPEN, DENIED, DENIED), "core:data": (OPEN, ASK_ADMIN, ASK_ADMIN),
    "core:usage": (OPEN, DENIED, DENIED), "core:system_check": (OPEN, DENIED, DENIED),
    "accounts:users": (OPEN, DENIED, DENIED), "backups:page": (OPEN, DENIED, DENIED),
    "marketing:meta": (OPEN, DENIED, DENIED), "gcal:page": (OPEN, DENIED, DENIED),
    "core:clinics": (DENIED, DENIED, DENIED),  # only on the operator's own installation
}


def test_role_matrix_with_denied_actions(client, django_user_model):
    owner = django_user_model.objects.create_superuser("q1owner", password="x" * 12)
    admin = django_user_model.objects.create_user("q1admin", password="x" * 12, is_staff=True)
    privileges.grant(admin, ["refunds", "merge", "schedule"])  # ID9: an Admin as accounts 0004 leaves them
    desk = django_user_model.objects.create_user("q1desk", password="x" * 12)
    doctor = django_user_model.objects.create_user("q1dr", password="x" * 12)
    Doctor.objects.create(name="Gelda Sintetike", user=doctor)
    arta, hidden = patient("Arta"), patient("Vip", "Owner", owner_only=True)
    per_patient = {"people:detail": arta, "core:patient_export": arta, "people:merge": arta}
    expect_person = {"people:detail": (OPEN, OPEN, OPEN), "core:patient_export": (OPEN, ASK_ADMIN, ASK_ADMIN),
                     "people:merge": (OPEN, OPEN, ASK_ADMIN)}
    for column, user in enumerate((owner, admin, desk, doctor)):
        client.force_login(user)
        col = min(column, 2)  # a doctor's login is a Staff login
        got = {name: client.get(reverse(name)).status_code for name in PAGES}
        assert got == {name: row[col] for name, row in PAGES.items()}, user.username
        for name, person in per_patient.items():
            assert client.get(reverse(name, args=[person.pk])).status_code == expect_person[name][col], (user, name)
        assert client.get(reverse("people:detail", args=[hidden.pk])).status_code == (OPEN if user == owner else DENIED)
    client.logout()
    for name in list(PAGES) + ["people:detail"]:
        url = reverse(name, args=[arta.pk]) if name == "people:detail" else reverse(name)
        response = client.get(url)
        assert response.status_code == LOGIN and "/login" in response["Location"], name

    # refused actions change nothing
    ledger.post(arta, D("100"), "EUR")
    client.force_login(desk)
    assert client.post(reverse("finance:day_close"), {"ALL": "0", "EUR": "100"}).status_code == ASK_ADMIN
    assert client.post(reverse("backups:now")).status_code == DENIED
    assert client.post(reverse("people:merge", args=[arta.pk]), {"other": hidden.pk}).status_code == ASK_ADMIN
    client.force_login(admin)
    assert client.post(reverse("people:merge", args=[hidden.pk]), {"other": arta.pk}).status_code == DENIED
    assert client.get(reverse("core:patient_export", args=[arta.pk])).status_code == ASK_ADMIN
    assert DayClose.objects.count() == 0 and Person.objects.filter(merged_into__isnull=False).count() == 0


def test_the_operator_installation_shows_only_the_clinic_list(client, django_user_model, settings):
    operator = django_user_model.objects.create_user("q1operator", password="x" * 12)
    owner = django_user_model.objects.create_superuser("q1owner", password="x" * 12)
    patient("Arta")
    settings.KARTELA_OPERATOR, settings.KARTELA_OPERATOR_ID = True, operator.pk
    client.force_login(operator)
    assert client.get(reverse("core:clinics")).status_code == OPEN
    for name in ("people:patient_list", "finance:overview", "core:data", "backups:page"):
        assert client.get(reverse(name)).status_code == DENIED, name  # no patient or money pages on the platform
    client.force_login(owner)  # even a clinic owner's account sees nothing on the operator's installation
    assert client.get(reverse("people:patient_list")).status_code == DENIED


# ---------- private documents and session expiry ----------

def test_private_documents_follow_the_patients_access(client, django_user_model):
    owner = django_user_model.objects.create_superuser("q1owner", password="x" * 12)
    admin = django_user_model.objects.create_user("q1admin", password="x" * 12, is_staff=True)
    desk = django_user_model.objects.create_user("q1desk", password="x" * 12)
    arta, hidden = patient("Arta"), patient("Vip", "Owner", owner_only=True)
    doc, _ = store(arta, SimpleUploadedFile("xray.pdf", PDF), Document.Folder.MEDICAL)
    secret, _ = store(hidden, SimpleUploadedFile("xray.pdf", PDF), Document.Folder.MEDICAL)
    url, secret_url = reverse("documents:original", args=[doc.pk]), reverse("documents:original", args=[secret.pk])
    response = client.get(url)
    assert response.status_code == LOGIN and "/login" in response["Location"]
    assert client.get("/" + doc.file.name).status_code in (302, 404)  # the stored name is no public address
    client.force_login(desk)
    response = client.get(url)
    assert response.status_code == OPEN and b"".join(response.streaming_content if response.streaming else
                                                     [response.content]) == PDF  # byte for byte
    for user in (desk, admin):
        client.force_login(user)
        assert client.get(secret_url).status_code == DENIED
    client.force_login(owner)
    assert client.get(secret_url).status_code == OPEN


def test_an_idle_session_expires_and_logging_out_ends_it(client, django_user_model, settings):
    assert settings.SESSION_COOKIE_AGE == 30 * 60 and settings.SESSION_SAVE_EVERY_REQUEST
    assert settings.SESSION_EXPIRE_AT_BROWSER_CLOSE and settings.SESSION_COOKIE_HTTPONLY
    django_user_model.objects.create_user("q1desk", password="q1-only-pass-123")
    assert client.post(reverse("accounts:login"), {"username": "q1desk", "password": "q1-only-pass-123"}).status_code == 302
    assert client.get(reverse("people:patient_list")).status_code == OPEN
    Session.objects.update(expire_date=timezone.now() - timedelta(seconds=1))  # 30 idle minutes went by
    assert client.get(reverse("people:patient_list")).status_code == LOGIN
    assert client.post(reverse("accounts:login"), {"username": "q1desk", "password": "q1-only-pass-123"}).status_code == 302
    cookie = client.cookies[settings.SESSION_COOKIE_NAME].value
    client.post(reverse("accounts:logout"))
    client.cookies[settings.SESSION_COOKIE_NAME] = cookie  # the old cookie, kept by someone
    assert client.get(reverse("people:patient_list")).status_code == LOGIN
