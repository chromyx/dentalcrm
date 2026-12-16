"""L1 automatic lab bills (Kartela_lab_automation.md, ROADMAP_pilot_gates.md): a bill e-mailed by the configured,
verified supplier source is read and saved with nobody retyping, only when everything is exact; uncertain bills wait
with the reason and nothing else written; a bill is never a patient, a scan or a patient's charge. Synthetic only."""

import threading
from datetime import date
from decimal import Decimal
from email.message import EmailMessage

import pytest
from django.db import connections
from django.utils import timezone
from weasyprint import HTML

from apps.clinic.lab import file_message
from apps.clinic.models import LabMailbox, LabMessage
from apps.core.models import ClinicSettings
from apps.documents.models import Document
from apps.finance import lab_bill, ledger, services
from apps.finance.models import BillIntake, ClinicCost, Expense, Payment, SupplierInvoice
from apps.finance.tests.test_l1b import head, job, rows  # noqa: F401 (job is a fixture)
from apps.people.models import Person

pytestmark = pytest.mark.django_db
D = Decimal
BILL = ("Laboratori Sintetik\nKlienti: Klinika Sintetike NIPT K00000000A\nFatura nr 2026/14\nData 31.03.2026\n"
        "Monedha EUR\n05.03.2026 Arta kurore J-101 80,00\n09.03.2026 Ben urë J-102 40,00\nTotali 120,00")


@pytest.fixture(autouse=True)
def source(settings, tmp_path):
    settings.MEDIA_ROOT = str(tmp_path)
    box = LabMailbox.get()
    box.senders, box.bill_senders, box.bill_supplier = "scan@lab.example", "bills@lab.example", "Laboratori Sintetik"
    box.trusted_receiver = "mx.example.com"  # the synthetic receiving server
    box.save()
    clinic = ClinicSettings.get()
    clinic.tax_id = "K00000000A"
    clinic.save()
    return box


def pdf(text):
    return HTML(string="<pre>" + text + "</pre>").write_pdf()


def mail(text=BILL, message_id="<bill-1@lab>", sender="bills@lab.example", subject="Fatura 2026/14", checked=True,
         files=1):
    msg = EmailMessage()
    msg["From"], msg["Subject"], msg["Message-ID"] = sender, subject, message_id
    if checked:
        msg["Authentication-Results"] = "mx.example.com; dkim=pass; spf=pass; dmarc=pass header.from=lab.example"
    msg.set_content("The bill is attached.")
    for n in range(files):
        msg.add_attachment(pdf(text), maintype="application", subtype="pdf", filename=f"fatura-{n}.pdf")
    return msg.as_bytes()


def untouched():
    return (Person.objects.count(), Document.objects.count(), LabMessage.objects.count(), Payment.objects.count())


def test_known_job_and_new_job_saved_once_with_nobody_retyping(job):
    before, doctors = untouched(), services.doctors_money()
    first = file_message(mail())
    assert first.status == BillIntake.Status.SAVED and first.document.name.startswith("lab-bills/")
    assert first.original.name.startswith("lab-mail/")  # the e-mail kept privately, byte for byte
    assert file_message(mail()) is None  # the same e-mail again
    again = file_message(mail(message_id="<bill-1-resent@lab>"))  # the same bill in a new e-mail
    assert again.status == BillIntake.Status.DUPLICATE and again.invoice == first.invoice
    invoice = SupplierInvoice.objects.get()
    job.refresh_from_db()
    new = ClinicCost.objects.get()
    assert job.invoice == invoice and (job.amount, job.status, job.paid_on) == (D("80"), "planned", None)
    assert (new.invoice, new.reference, new.amount, new.status, new.method) == (invoice, "J-102", D("40.00"), "planned", "")
    assert services.cost_report(None, None)["owed"] == [{"supplier": "Laboratori Sintetik", "currency": "EUR",
                                                         "amount": D("120")}]
    assert ledger.day_totals(timezone.localdate()) == {} and ledger.day_totals(date(2026, 3, 31)) == {}  # no cash
    assert untouched() == before and ledger.owed(job.person) == {} and services.doctors_money() == doctors

    lek = BILL.replace("2026/14", "2026/15").replace("Monedha EUR", "Monedha ALL").replace("J-101 80,00", "J-201 8.000") \
        .replace("J-102 40,00", "J-202 2.000").replace("Totali 120,00", "Totali 10.000")
    assert file_message(mail(lek, message_id="<bill-2@lab>")).status == BillIntake.Status.SAVED
    assert lab_bill.pay(invoice, "transfer", date(2026, 4, 2)) == 2  # the EUR bill paid by bank transfer
    assert services.cost_report(None, None)["owed"] == [{"supplier": "Laboratori Sintetik", "currency": "ALL",
                                                         "amount": D("10000")}]  # each currency apart, only it cleared
    assert ledger.day_totals(date(2026, 4, 2)) == {} and Payment.objects.count() == 0  # the drawer never moved


@pytest.mark.django_db(transaction=True)
def test_the_same_bill_from_two_workers_at_once_is_saved_once():
    person = Person.objects.create(first_name="Besa", last_name="Paralele")
    Expense.objects.create(person=person, category="lab", amount=D("80"), currency="EUR", date=date(2026, 3, 5),
                           supplier="Laboratori Sintetik", reference="J-101", status=Expense.Status.PLANNED)
    ready, errors = threading.Barrier(4, timeout=15), []

    def worker(message_id):
        try:
            ready.wait()
            file_message(mail(message_id=message_id))
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)
        finally:
            connections.close_all()

    threads = [threading.Thread(target=worker, args=(m,)) for m in ("<a@lab>", "<a@lab>", "<b@lab>", "<c@lab>")]
    for t in threads:
        t.start()
    for t in threads:
        t.join(30)
    assert not errors and SupplierInvoice.objects.count() == 1 and ClinicCost.objects.count() == 1
    assert sorted(BillIntake.objects.values_list("status", flat=True)) == ["duplicate", "duplicate", "saved"]


def test_a_failure_part_way_saves_nothing_and_the_retry_saves_once(job, monkeypatch):
    real, calls = ClinicCost.save, []

    def flaky(self, *args, **kwargs):
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("synthetic interruption")
        return real(self, *args, **kwargs)

    monkeypatch.setattr(ClinicCost, "save", flaky)
    with pytest.raises(RuntimeError):
        file_message(mail())
    job.refresh_from_db()
    assert not BillIntake.objects.exists() and not SupplierInvoice.objects.exists() and job.invoice is None
    assert file_message(mail()).status == BillIntake.Status.SAVED  # the same e-mail, read again
    assert SupplierInvoice.objects.count() == 1 and ClinicCost.objects.count() == 1


@pytest.mark.parametrize("change", [("J-102 40,00", "J-103 40,00"), ("Ben urë", "Beni urë"),
                                    ("J-102 40,00\nTotali 120,00", "J-102 45,00\nTotali 125,00"),
                                    ("Data 31.03.2026", "Data 30.03.2026")])
def test_the_same_number_with_other_contents_waits(job, change):
    file_message(mail())
    held = file_message(mail(BILL.replace(*change), message_id="<bill-changed@lab>"))
    if change[1].startswith("Beni"):  # a description is not part of the bill's identity: the same bill again
        assert held.status == BillIntake.Status.DUPLICATE
    else:
        assert (held.status, held.reason, held.invoice) == (BillIntake.Status.REVIEW, "changed", None)
    assert SupplierInvoice.objects.count() == 1 and ClinicCost.objects.count() == 1


def test_a_changed_reference_is_never_taken_as_a_retry(job):
    lines = rows(first=f"expense:{job.pk}")
    invoice, created = lab_bill.confirm(head(), lines, "")
    assert created and lab_bill.confirm(head(), lines, "") == (invoice, False)
    lines[1]["reference"] = "J-999"
    with pytest.raises(lab_bill.ValidationError):
        lab_bill.confirm(head(), lines, "")
    assert SupplierInvoice.objects.count() == 1 and ClinicCost.objects.count() == 1


@pytest.mark.parametrize("case, reason", [
    ({"text": BILL.replace("Monedha EUR\n", "")}, "currency"),
    ({"text": BILL.replace("K00000000A", "L99999999B")}, "clinic"),  # addressed to another clinic
    ({"text": BILL.replace("Laboratori Sintetik", "Lab Tjeter")}, "supplier"),
    ({"text": BILL.replace("Totali 120,00", "Totali 130,00")}, "total"),
    ({"text": BILL.replace(" J-102", "")}, "reference"),
    ({"text": BILL.replace("Data 31.03.2026\n", "")}, "fields"),
    ({"files": 2}, "pdf"),
    ({"files": 0}, "pdf"),
    ({"sender": "scan@lab.example"}, "source"),  # a scan address sending a bill: never saved by itself
])
def test_uncertain_bills_wait_with_the_reason_and_nothing_else_written(job, case, reason):
    before = untouched()
    held = file_message(mail(**case))
    job.refresh_from_db()
    assert (held.status, held.reason) == (BillIntake.Status.REVIEW, reason) and held.original.name
    assert not SupplierInvoice.objects.exists() and not ClinicCost.objects.exists() and job.invoice is None
    assert untouched() == before


def test_without_the_supplier_source_nothing_is_saved_and_a_faked_sender_is_ignored(job, source):
    assert file_message(mail(checked=False)).reason == "source"  # "From" not checked by the mail server: it waits
    assert file_message(mail(sender="someone@else.example", message_id="<x@lab>")) is None
    source.bill_senders = ""
    source.save()
    assert file_message(mail(message_id="<y@lab>", sender="scan@lab.example")).reason == "source"
    assert not SupplierInvoice.objects.exists() and not Person.objects.exclude(pk=job.person_id).exists()


def test_unclear_matches_wait(job):
    ClinicCost.objects.create(kind="Lab", amount=D("40"), currency="EUR", date=date(2026, 3, 9), status="planned",
                              supplier="Laboratori Sintetik")  # a €40 job recorded without its reference
    assert (file_message(mail()).reason, file_message(mail(BILL.replace("J-101 80,00", "J-101 85,00")
                                                           .replace("120,00", "125,00"), message_id="<2@lab>")).reason) \
        == ("match", "match")  # unreferenced same amount; reference with another amount
    assert not SupplierInvoice.objects.exists()


def test_a_reference_already_billed_waits(job):
    file_message(mail())
    other = BILL.replace("2026/14", "2026/16").replace("J-101 80,00\n", "").replace("120,00", "40,00")
    held = file_message(mail(other, message_id="<3@lab>"))
    assert (held.status, held.reason) == ("review", "billed") and SupplierInvoice.objects.count() == 1


def test_a_scan_keeps_its_route():
    arta = Person.objects.create(first_name="Arta", last_name="Skanimi")
    msg = EmailMessage()
    msg["From"], msg["Subject"], msg["Message-ID"] = "scan@lab.example", "Skanimi Arta", "<scan-1@lab>"
    msg["Authentication-Results"] = "mx.example.com; dmarc=pass"
    msg.set_content("Scan")
    msg.add_attachment(pdf("Skanim"), maintype="application", subtype="pdf", filename="ceph.pdf")
    record = file_message(msg.as_bytes())
    from apps.clinic.models import ScanIntake

    # L2: a scan goes to the scans (filed only by an order code, test_l2_scans.py), never to the bills
    assert isinstance(record, ScanIntake) and list(Person.objects.all()) == [arta]
    assert not BillIntake.objects.exists() and not SupplierInvoice.objects.exists()


def test_held_bill_continues_after_the_settings_are_put_right(job, source, django_user_model):
    from apps.finance import bill_intake

    source.bill_supplier = "Lab Tjeter"
    source.save()
    held = file_message(mail())
    assert held.reason == "supplier"
    source.bill_supplier = "Laboratori Sintetik"
    source.save()
    admin = django_user_model.objects.create_user("admin", password="x" * 12, is_staff=True)
    done = bill_intake.retry(held, admin)
    assert done.status == BillIntake.Status.SAVED and done.resolved_by == admin and SupplierInvoice.objects.count() == 1
    assert bill_intake.retry(done, admin).invoice == done.invoice  # pressed again: nothing new


class FakeImap:
    """A synthetic mailbox: no network, no real mail."""

    def __init__(self, messages):
        self.messages, self.seen = messages, set()

    def __call__(self, host, timeout=None):
        return self

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def login(self, *args):
        pass

    def select(self, *args):
        pass

    def search(self, *args):
        return "OK", [b" ".join(str(n).encode() for n in self.messages if n not in self.seen)]

    def fetch(self, num, what):
        assert "PEEK" in what  # reading never marks it read by itself
        return "OK", [(b"", self.messages[int(num)])]

    def store(self, num, flags, flag):
        self.seen.add(int(num))


def test_the_mailbox_marks_a_mail_read_only_once_handled(job, source, monkeypatch):
    from apps.clinic import lab

    source.active, source.username, source.password_encrypted = True, "box@clinic.example", "x"
    source.save()
    fake = FakeImap({1: mail()})
    monkeypatch.setattr(lab.imaplib, "IMAP4_SSL", fake)
    monkeypatch.setattr(LabMailbox, "password", property(lambda self: "synthetic"))
    monkeypatch.setattr(lab, "file_message", lambda raw: (_ for _ in ()).throw(RuntimeError("synthetic outage")))
    assert lab.read_mailbox() == 0 and fake.seen == set() and "synthetic outage" in LabMailbox.get().last_error
    monkeypatch.undo()
    monkeypatch.setattr(lab.imaplib, "IMAP4_SSL", fake)
    monkeypatch.setattr(LabMailbox, "password", property(lambda self: "synthetic"))
    assert lab.read_mailbox() == 1 and fake.seen == {1} and SupplierInvoice.objects.count() == 1
    assert LabMailbox.get().last_error == ""


# ---------- Finances → Lab bills received (admins only) ----------

def login(client, django_user_model, **flags):
    client.force_login(django_user_model.objects.create_user("u" + str(len(flags)), password="x" * 12, **flags))
    return client


def test_the_list_is_for_administrators_and_its_actions_are_recorded(client, django_user_model, job, source):
    from django.conf import settings as dj
    from django.urls import reverse

    from apps.audit.models import AuditLog

    source.bill_supplier = "Lab Tjeter"
    source.save()
    held = file_message(mail())
    url = reverse("finance:bills_received")
    login(client, django_user_model)  # reception
    assert client.get(url).status_code in (403, 404)
    assert client.get(reverse("finance:bill_received_document", args=[held.pk])).status_code in (403, 404)
    assert client.post(url, {"action": "retry", "intake": held.pk}).status_code in (403, 404)
    login(client, django_user_model, is_staff=True)  # an administrator
    page = client.get(url).content.decode()
    assert "The bill does not name the configured supplier." in page and "Try again" in page
    assert client.get(reverse("finance:bill_received_document", args=[held.pk]))["Cache-Control"] == "private, no-store"
    client.post(url, {"action": "open", "intake": held.pk})
    assert client.session["lab_bill"]["path"] == held.document.name  # the manual check, the PDF already read
    source.bill_supplier = "Laboratori Sintetik"
    source.save()
    client.post(url, {"action": "retry", "intake": held.pk})
    invoice = SupplierInvoice.objects.get()
    assert "Paid by bank transfer" in client.get(url).content.decode()
    client.post(url, {"action": "pay", "invoice": invoice.pk})
    assert services.cost_report(None, None)["owed"] == [] and ledger.day_totals(timezone.localdate()) == {}
    other = file_message(mail(BILL.replace("Monedha EUR\n", ""), message_id="<odd@lab>"))
    client.post(url, {"action": "dismiss", "intake": other.pk})
    assert BillIntake.objects.get(pk=other.pk).status == "dismissed" and BillIntake.objects.count() == 2
    assert AuditLog.objects.filter(content_type__model="billintake", object_id=str(other.pk), action="update").exists()
    for lang, words in (("it", "Fatture del laboratorio ricevute"), ("sq", "Faturat e laboratorit të marra")):
        client.cookies[dj.LANGUAGE_COOKIE_NAME] = lang
        assert words in client.get(url).content.decode()


# ---------- L1 review corrections (Lab_invoice_Codex_review.md) ----------

@pytest.mark.parametrize("old, new, reason", [
    ("K00000000A", "K00000000AX", "clinic"),  # the NIPT exactly, on its own line
    ("Laboratori Sintetik", "Laboratori SintetikPlus", "supplier"),  # the supplier exactly, on the first line
    ("Data 31", "Data 30.03.2026\nData 31", "fields"),
    ("Totali", "Totali 130,00\nTotali", "fields"),
    ("J-102", "J-102 J-103", "reference"),  # two references on one line
    ("40,00", "-40,00", "line"),  # a credit is never read as +40
    ("Monedha EUR", "Monedha EUR / USD", "currency"),
    ("Totali", "Extra J-888 amount unreadable\nTotali", "line"),  # a partial line
])
def test_every_uncertain_bill_waits_and_writes_nothing(job, old, new, reason):
    before = untouched()
    held = file_message(mail(BILL.replace(old, new)))
    assert (held.status, held.reason) == ("review", reason)
    assert (SupplierInvoice.objects.count(), ClinicCost.objects.count(), untouched()) == (0, 0, before)


def test_a_job_without_a_supplier_is_no_evidence(job):
    job.supplier = ""
    job.save()
    held = file_message(mail())
    assert (held.status, held.reason) == ("review", "match") and not ClinicCost.objects.exists()  # never a 2nd J-101


def test_the_same_message_id_with_another_attachment_is_kept_apart(job):
    first = file_message(mail())
    held = file_message(mail(BILL.replace("J-102", "J-999")))  # same Message-ID, the job reference changed
    assert (held.status, held.reason) == ("review", "resent") and held.pk != first.pk and held.original
    assert file_message(mail(BILL.replace("J-102", "J-999"))) is None  # that same e-mail again: ignored
    from apps.finance import bill_intake

    assert bill_intake.retry(held, None).status == "review"  # never saved by itself
    assert SupplierInvoice.objects.count() == 1 and ClinicCost.objects.count() == 1


def test_an_unreadable_pdf_from_the_bill_address_is_never_lost(source):
    raw = mail("image only", subject="Monthly statement").replace(b"fatura-0.pdf", b"monthly0.pdf")
    held = file_message(raw)
    assert held is not None and held.status == "review" and held.original and held.document
    assert not Person.objects.exists() and not Document.objects.exists() and not LabMessage.objects.exists()


@pytest.mark.parametrize("header", [
    "mx.attacker.example; dmarc=pass header.from=lab.example",  # another server
    "mx.example.com; dmarc=pass header.from=other.example",  # not the sender's domain
    "mx.example.com; dmarc=fail header.from=lab.example; dkim=pass; spf=pass",
    "mx.example.com; spf=pass; dkim=pass",  # no DMARC for the domain
])
def test_only_the_receiving_servers_own_dmarc_pass_posts(job, header):
    raw = mail(checked=False).replace(b"Subject:", f"Authentication-Results: {header}\nSubject:".encode(), 1)
    held = file_message(raw)
    assert (held.status, held.reason) == ("review", "source") and not SupplierInvoice.objects.exists()


def test_a_forged_lower_header_is_not_trusted(job):
    raw = mail(checked=False).replace(b"Subject:", b"Authentication-Results: mx.example.com; dmarc=fail header.from="
                                      b"lab.example\nAuthentication-Results: mx.example.com; dmarc=pass header.from="
                                      b"lab.example\nSubject:", 1)  # only the top line is the receiver's own
    assert file_message(raw).reason == "source" and not SupplierInvoice.objects.exists()


@pytest.mark.django_db(transaction=True)
def test_two_bill_numbers_with_the_same_new_jobs_at_once_save_one(source):
    ready, errors = threading.Barrier(2, timeout=20), []

    def worker(n):
        try:
            data = mail(BILL.replace("2026/14", f"2026/{n}"), message_id=f"<{n}@lab>")
            ready.wait()  # both start together, before the supplier's lock
            file_message(data)
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)
        finally:
            connections.close_all()

    threads = [threading.Thread(target=worker, args=(n,)) for n in (14, 15)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(40)
    assert not errors
    assert (SupplierInvoice.objects.count(), ClinicCost.objects.count(),
            BillIntake.objects.filter(status="review").count()) == (1, 2, 1)
    assert ledger.day_totals(timezone.localdate()) == {}


@pytest.fixture
def english():
    from django.utils import translation

    with translation.override("en"):  # the messages are matched in English, whatever an earlier test left active
        yield


def test_manual_bill_keeps_a_credit_negative_and_never_a_second_cost_for_a_reference(job, english):
    lines, total = lab_bill.parse("Lab\n09.03.2026 Kreditim J-102 -40,00\nTotali 40,00")
    assert [r["amount"] for r in lines] == [D("-40.00")]
    with pytest.raises(lab_bill.ValidationError, match="credit"):
        lab_bill.confirm(head(total=None), [{**lines[0], "choice": "new"}], "")
    with pytest.raises(lab_bill.ValidationError, match="already recorded"):
        lab_bill.confirm(head(total=None), [{**rows()[0], "choice": "new"}], "")  # J-101 exists: link it
    assert not SupplierInvoice.objects.exists() and not ClinicCost.objects.exists()


def test_every_unpaid_bill_is_listed_however_many(client, django_user_model):
    from django.urls import reverse

    for n in range(35):
        invoice = SupplierInvoice.objects.create(supplier="Laboratori Sintetik", supplier_key="laboratori sintetik",
                                                 number=f"OLD-{n}", date=date(2026, 1, 1), currency="EUR")
        BillIntake.objects.create(message_id=f"<old-{n}@lab>", status="saved", invoice=invoice)
        ClinicCost.objects.create(kind="Lab", amount=D("10"), currency="EUR", date=date(2026, 1, 1), status="planned",
                                  supplier="Laboratori Sintetik", invoice=invoice)
    login(client, django_user_model, is_staff=True)
    page = client.get(reverse("finance:bills_received")).content.decode()
    assert page.count('name="action" value="pay"') == 35


def test_one_address_cannot_send_both_scans_and_bills():
    from apps.clinic.forms import LabMailboxForm

    form = LabMailboxForm({"host": "imap.example.com", "username": "box@clinic.example", "senders": "lab@lab.example",
                           "bill_senders": "Lab@lab.example", "bill_supplier": "Laboratori Sintetik",
                           "trusted_receiver": "mx.example.com"}, instance=LabMailbox.get())
    assert not form.is_valid()


# ---------- L1 delivery review (review_lab_delivery.py): Message-ID missing or reused ----------

def without_id(raw):
    return b"\n".join(line for line in raw.split(b"\n") if not line.lower().startswith(b"message-id:"))


def test_a_bill_without_message_id_is_kept_once_for_review(job):
    from apps.finance import bill_intake

    raw = without_id(mail())
    held = file_message(raw)
    assert (held.status, held.reason) == ("review", "noid") and held.original and held.document
    assert held.message_id.startswith(bill_intake.NO_ID)
    assert [file_message(raw) for _ in range(2)] == [None, None]  # the same delivery retried: kept once
    assert bill_intake.retry(held, None).status == "review"  # never saved by itself
    other = file_message(without_id(mail(BILL.replace("2026/14", "2026/18"))))  # another bill, also without an ID
    assert other.reason == "noid" and BillIntake.objects.count() == 2
    assert not SupplierInvoice.objects.exists() and not ClinicCost.objects.exists() and untouched()[:3] == (1, 0, 0)


def test_a_scan_without_message_id_is_never_a_bill():
    msg = EmailMessage()
    msg["From"], msg["Subject"] = "scan@lab.example", "Skanimi Arta"
    msg["Authentication-Results"] = "mx.example.com; dmarc=pass"
    msg.set_content("Scan")
    held = file_message(msg.as_bytes())  # L2: kept once for a person (a scan), never a bill or a patient
    assert held.reason == "noid" and not BillIntake.objects.exists() and not Person.objects.exists()


@pytest.mark.django_db(transaction=True)
def test_two_bills_delivered_at_once_with_one_message_id(source):
    other = BILL.replace("2026/14", "2026/17").replace("J-101", "J-301").replace("J-102", "J-302")
    ready, errors = threading.Barrier(2, timeout=20), []

    def deliver(raw):
        try:
            ready.wait()  # both arrive together, before the Message-ID's lock
            file_message(raw)
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)
        finally:
            connections.close_all()

    raws = [mail(), mail(other)]  # the same Message-ID, two different bills
    threads = [threading.Thread(target=deliver, args=(r,)) for r in raws]
    for t in threads:
        t.start()
    for t in threads:
        t.join(40)
    assert not errors
    assert (SupplierInvoice.objects.count(), ClinicCost.objects.count()) == (1, 2)
    assert list(BillIntake.objects.filter(status="review").values_list("reason", flat=True)) == ["resent"]
    assert [file_message(r) for r in raws] == [None, None]  # both deliveries retried: nothing new
    assert BillIntake.objects.count() == 2 and ledger.day_totals(timezone.localdate()) == {}
