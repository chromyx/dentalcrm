"""L2 scanner → chart → doctor (../Kartela_L2_scanner.md): a scan is filed only by this clinic's exact, open order
code from the verified scan address, once, on the right chart and visit, its doctor told once; everything else waits
and no chart changes. Never a patient, an appointment, a finished visit, a charge or a bill. Synthetic only."""

import hashlib
import threading
from datetime import date
from email.message import EmailMessage

import pytest
from django.db import connections
from django.urls import reverse
from weasyprint import HTML

from apps.audit.models import AuditLog
from apps.clinic import scans
from apps.clinic.lab import file_message
from apps.clinic.models import Doctor, LabMailbox, ScanIntake, ScanOrder
from apps.documents.models import Document
from apps.finance.models import BillIntake, ClinicCost, Expense, Payment, SupplierInvoice
from apps.people.models import Person
from apps.people.services import make_patient
from apps.visits.models import Appointment, Visit

pytestmark = pytest.mark.django_db
PDF = HTML(string="<p>Skanim sintetik</p>").write_pdf()
def _png():
    from io import BytesIO

    from PIL import Image

    out = BytesIO()
    Image.new("L", (8, 8), 128).save(out, "PNG")
    return out.getvalue()


PNG = _png()


@pytest.fixture(autouse=True)
def box(settings, tmp_path):
    settings.MEDIA_ROOT = str(tmp_path)
    b = LabMailbox.get()
    b.senders, b.scan_prefix, b.trusted_receiver = "scan@lab.example", "AAA", "mx.example.com"
    b.bill_senders, b.bill_supplier = "bills@lab.example", "Laboratori Sintetik"
    b.save()
    return b


@pytest.fixture
def clinic(django_user_model):
    """Two patients with the same name and the same (family) phone; a visit each; the scan is ordered for the second."""
    user = django_user_model.objects.create_user("drgelda", password="x" * 12)
    doctor = Doctor.objects.create(name="Gelda Sintetike", user=user)
    people = []
    for _ in range(2):
        p = Person.objects.create(first_name="Arta", last_name="Sintetike", phone="+355691234567")
        make_patient(p)
        people.append(p)
    visits = [Visit.objects.create(person=p, number=1, status=Visit.Status.BOOKED, date=date(2026, 3, 10), doctor=doctor)
              for p in people]
    order = scans.new_order(visits[1])
    return {"people": people, "visits": visits, "order": order, "doctor": doctor, "user": user}


def scan(code="", message_id="<scan-1@lab>", sender="scan@lab.example", subject=None, files=(("ceph.pdf", PDF),),
         header="mx.example.com; dmarc=pass header.from=lab.example", body="Scan attached."):
    msg = EmailMessage()
    msg["From"], msg["Subject"] = sender, subject if subject is not None else f"Arta Sintetike +355691234567 {code}"
    if message_id:
        msg["Message-ID"] = message_id
    if header:
        msg["Authentication-Results"] = header
    msg.set_content(body)
    for name, data in files:
        msg.add_attachment(data, maintype="application", subtype="octet-stream", filename=name)
    return msg.as_bytes()


def money():
    return (Payment.objects.count(), Expense.objects.count(), ClinicCost.objects.count(), SupplierInvoice.objects.count(),
            Appointment.objects.count(), Person.objects.count(),
            list(Visit.objects.order_by("pk").values_list("status", "pricing", "done_at")))


def test_codes_are_this_clinics_and_checked():
    order_code = "AAA-" + "".join("ABCDEFGH") + "-" + scans._check("AAA", "ABCDEFGH")
    assert scans.valid("AAA", "ABCDEFGH", order_code[-1])
    assert not scans.valid("AAA", "ABCDEFGJ", order_code[-1]) and not scans.valid("BBB", "ABCDEFGH", order_code[-1])
    LabMailbox.objects.update(senders="")
    visit = Visit.objects.create(person=Person.objects.create(first_name="A", last_name="B"), number=1)
    with pytest.raises(scans.ValidationError):  # off until set up
        scans.new_order(visit)


def test_the_exact_code_files_once_on_the_right_chart_and_visit(clinic):
    before, order = money(), clinic["order"]
    record = file_message(scan(order.code))
    assert record.status == "filed" and record.order == order
    doc = Document.objects.get()
    assert (doc.person, doc.visit, doc.folder) == (clinic["people"][1], clinic["visits"][1], "xray")
    assert doc.sha256 == hashlib.sha256(PDF).hexdigest() and doc.file.open("rb").read() == PDF  # byte for byte
    assert record.original.name.startswith("lab-mail/")
    assert ScanOrder.objects.get(pk=order.pk).status == "received"
    assert file_message(scan(order.code)) is None  # the same e-mail again
    again = file_message(scan(order.code, message_id="<scan-1-resent@lab>"))  # a new delivery for a received order
    assert (again.status, again.reason) == ("review", "received") and Document.objects.count() == 1
    assert money() == before  # no patient, appointment, finished visit, charge, cost or bill
    assert not Document.objects.filter(person=clinic["people"][0]).exists()  # the namesake's chart never changes


def test_the_doctor_is_told_once_and_only_the_doctor(clinic, client, django_user_model):
    record = file_message(scan(clinic["order"].code))
    client.force_login(clinic["user"])
    home = client.get(reverse("clinic:home")).content.decode()
    assert reverse("clinic:scan_open", args=[record.pk]) in home
    opened = client.get(reverse("clinic:scan_open", args=[record.pk]))
    assert opened.status_code == 302 and opened.url.endswith("?tab=documents")
    assert ScanIntake.objects.get(pk=record.pk).seen_at and reverse("clinic:scan_open", args=[record.pk]) not in client.get(
        reverse("clinic:home")).content.decode()  # shown once
    other = django_user_model.objects.create_user("drother", password="x" * 12)
    Doctor.objects.create(name="Other Sintetik", user=other)
    client.force_login(other)
    assert reverse("clinic:scan_open", args=[record.pk]) not in client.get(reverse("clinic:home")).content.decode()


@pytest.mark.parametrize("make, reason", [
    (lambda o: scan(""), "names"),  # no code, and two patients have the name
    (lambda o: scan("", subject="Skanim i ri"), "noname"),  # no code, no name: never a patient
    (lambda o: scan(f"{o.code} AAA-ABCDEFGH-{scans._check('AAA', 'ABCDEFGH')}"), "codes"),
    (lambda o: scan(o.code[:-1] + ("A" if o.code[-1] != "A" else "B")), "badcode"),
    (lambda o: scan(f"BBB-{o.code[4:12]}-{scans._check('BBB', o.code[4:12])}"), "clinic"),  # another clinic's code
    (lambda o: scan(f"AAA-ABCDEFGH-{scans._check('AAA', 'ABCDEFGH')}"), "unknown"),
    (lambda o: scan(o.code, header=None), "source"),  # not checked by the receiving server
    (lambda o: scan(o.code, header="mx.attacker.example; dmarc=pass header.from=lab.example"), "source"),
    (lambda o: scan(o.code, files=(("upper.stl", b"solid scan"),)), "type"),
])
def test_uncertain_scans_wait_and_no_chart_changes(clinic, make, reason):
    before = money()
    held = file_message(make(clinic["order"]))
    assert (held.status, held.reason) == ("review", reason) and held.original
    assert not Document.objects.exists() and ScanOrder.objects.get(pk=clinic["order"].pk).status == "open"
    assert money() == before


def test_a_cancelled_order_and_switched_off_scans_file_nothing(clinic, box):
    scans.cancel_order(clinic["order"])
    assert file_message(scan(clinic["order"].code)).reason == "cancelled"
    box.senders = ""
    box.save()
    switched_off = file_message(scan(clinic["order"].code, message_id="<2@lab>"))
    assert switched_off is None or switched_off.status == "review"
    assert not Document.objects.exists()


def test_repeated_and_changed_message_ids(clinic):
    from apps.finance.bill_intake import NO_ID

    first = file_message(scan(clinic["order"].code))
    held = file_message(scan(clinic["order"].code, files=(("ceph.png", PNG),)))  # same Message-ID, another file
    assert (held.status, held.reason) == ("review", "resent") and Document.objects.count() == 1
    no_id = scan(clinic["order"].code, message_id="")
    kept = file_message(no_id)
    assert (kept.reason, kept.message_id.startswith(NO_ID)) == ("noid", True)
    assert file_message(no_id) is None and ScanIntake.objects.count() == 3 and first.status == "filed"
    assert scans.retry(kept, None).status == "review"  # never filed by itself


def test_a_bill_and_a_scan_sharing_a_message_id_never_lose_the_bill(clinic):
    from apps.finance.tests.test_l1_intake import mail

    file_message(scan(clinic["order"].code, message_id="<shared@lab>"))
    bill = file_message(mail(message_id="<shared@lab>"))  # the bill address, the same Message-ID
    assert isinstance(bill, BillIntake) and Document.objects.count() == 1
    held = file_message(scan(clinic["order"].code, message_id="<bill-first@lab>", sender="bills@lab.example"))
    assert isinstance(held, BillIntake) and held.status == "review"  # from the bill address: never a scan
    invoice_like = scan(clinic["order"].code, message_id="<inv@lab>", subject="Fatura 2026/14")
    assert isinstance(file_message(invoice_like), BillIntake)  # a bill from the scan address: a bill, held
    assert Document.objects.count() == 1 and ScanOrder.objects.get(pk=clinic["order"].pk).status == "received"


def test_a_failure_part_way_files_nothing_and_the_retry_files_once(clinic, monkeypatch):
    from apps.documents import services as documents

    real, calls = documents.store, []

    def flaky(*args, **kwargs):
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("synthetic interruption")
        return real(*args, **kwargs)

    monkeypatch.setattr(documents, "store", flaky)
    with pytest.raises(RuntimeError):
        file_message(scan(clinic["order"].code))
    assert not ScanIntake.objects.exists() and not Document.objects.exists()
    assert ScanOrder.objects.get(pk=clinic["order"].pk).status == "open"
    assert file_message(scan(clinic["order"].code)).status == "filed" and Document.objects.count() == 1


@pytest.mark.django_db(transaction=True)
def test_two_workers_at_once_file_one_scan(django_user_model):
    p = Person.objects.create(first_name="Besa", last_name="Paralele")
    order = scans.new_order(Visit.objects.create(person=p, number=1, status=Visit.Status.BOOKED))
    ready, errors = threading.Barrier(4, timeout=20), []
    raws = [scan(order.code, message_id="<same@lab>")] * 2 + [
        scan(order.code, message_id="<b@lab>", files=(("b.png", PNG),)),
        scan(order.code, message_id="<c@lab>", files=(("c.pdf", HTML(string="<p>C</p>").write_pdf()),))]

    def worker(raw):
        try:
            ready.wait()  # all together, before any lock
            file_message(raw)
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)
        finally:
            connections.close_all()

    threads = [threading.Thread(target=worker, args=(r,)) for r in raws]
    for t in threads:
        t.start()
    for t in threads:
        t.join(40)
    assert not errors and Document.objects.count() == 1
    assert sorted(ScanIntake.objects.values_list("status", flat=True)) == ["filed", "review", "review"]


def test_people_check_link_correct_and_set_aside_with_history(clinic, client, django_user_model):
    held = file_message(scan(""))  # a name two patients have: waits
    url = reverse("clinic:scans")
    client.force_login(django_user_model.objects.create_user("reception", password="x" * 12))
    assert client.get(url).status_code in (403, 404)
    assert client.post(url, {"action": "link", "intake": held.pk, "code": clinic["order"].code}).status_code in (403, 404)
    client.force_login(django_user_model.objects.create_user("admin", password="x" * 12, is_staff=True))
    page = client.get(url).content.decode()
    assert "More than one patient has this name" in page and clinic["order"].code in page
    assert "Lab scans" in client.get(reverse("clinic:home")).content.decode()
    client.post(url, {"action": "link", "intake": held.pk, "code": clinic["order"].code.lower()})
    held.refresh_from_db()
    assert held.status == "filed" and held.resolved_by.username == "admin" and Document.objects.count() == 1
    client.post(url, {"action": "unlink", "intake": held.pk})  # it was the wrong order: corrected
    held.refresh_from_db()
    assert (held.status, held.reason, held.order) == ("review", "unlinked", None)
    assert Document.all_objects.get().archived_at and not Document.objects.exists()  # kept, archived
    assert ScanOrder.objects.get(pk=clinic["order"].pk).status == "open"
    client.post(url, {"action": "dismiss", "intake": held.pk})
    assert ScanIntake.objects.get(pk=held.pk).status == "dismissed"
    assert AuditLog.objects.filter(content_type__model="scanintake", object_id=str(held.pk)).count() >= 3
    client.post(url, {"action": "cancel", "order": clinic["order"].pk})
    assert ScanOrder.objects.get(pk=clinic["order"].pk).status == "cancelled"
    for lang, words in (("it", "Scansioni del laboratorio"), ("sq", "Skanimet e laboratorit")):
        client.cookies["django_language"] = lang
        assert words in client.get(url).content.decode()


def test_ordering_from_the_visits_tab(clinic, client, django_user_model, box):
    client.force_login(django_user_model.objects.create_user("reception", password="x" * 12))
    patient = clinic["people"][0]
    tab = reverse("people:detail", args=[patient.pk]) + "?tab=visits"
    assert "Order a scan" in client.get(tab).content.decode()
    client.post(reverse("clinic:scan_order_new", args=[clinic["visits"][0].pk]))
    order = ScanOrder.objects.get(visit=clinic["visits"][0])
    assert order.code.startswith("AAA-") and scans.valid(*order.code.split("-")) and order.doctor == clinic["doctor"]
    assert order.code in client.get(tab).content.decode()
    hidden = Person.objects.create(first_name="Owner", last_name="Only", owner_only=True)
    secret = Visit.objects.create(person=hidden, number=1)
    assert client.post(reverse("clinic:scan_order_new", args=[secret.pk])).status_code == 404
    box.scan_prefix = ""
    box.save()
    assert "Order a scan" not in client.get(tab).content.decode()


# ---------- L2 review corrections (review_scanner_l2.py): Owner-only charts, documents already on a chart ----------

def owner_only(clinic):
    p = clinic["people"][1]
    p.owner_only = True
    p.save(update_fields=["owner_only"])
    return clinic["order"]


def test_owner_only_orders_stay_the_owners_on_every_list_and_action(clinic, client, django_user_model, box):
    order, url = owner_only(clinic), reverse("clinic:scans")
    filed = file_message(scan(order.code))
    held = file_message(scan(order.code, message_id="<again@lab>", files=(("b.png", PNG),)))  # names the order
    assert (held.reason, held.detail) == ("received", order.code)
    client.force_login(django_user_model.objects.create_user("admin", password="x" * 12, is_staff=True))
    page = client.get(url).content.decode()
    assert order.code not in page and "The order already received its scan." not in page
    home = client.get(reverse("clinic:home")).content.decode()
    assert "Lab scans" in home and "1 to check" not in home  # the count leaves it out too
    for data in ({"action": "unlink", "intake": filed.pk}, {"action": "dismiss", "intake": held.pk},
                 {"action": "retry", "intake": held.pk}):
        assert client.post(url, data).status_code == 404
    assert client.get(reverse("clinic:scan_open", args=[filed.pk])).status_code == 404
    scans.unlink(filed, None)  # the Owner (below) corrects it; reopen the order to try cancel and link
    filed.refresh_from_db()
    assert client.post(url, {"action": "cancel", "order": order.pk}).status_code == 404
    waiting = file_message(scan("", message_id="<nocode@lab>"))  # visible, but linking it to the hidden order: refused
    client.post(url, {"action": "link", "intake": waiting.pk, "code": order.code})
    assert ScanIntake.objects.get(pk=waiting.pk).status == "review"
    assert ScanOrder.objects.get(pk=order.pk).status == "open" and not Document.objects.exists()
    client.force_login(django_user_model.objects.create_superuser("owner", password="x" * 12))
    assert order.code in client.get(url).content.decode()
    client.post(url, {"action": "link", "intake": waiting.pk, "code": order.code})
    assert ScanIntake.objects.get(pk=waiting.pk).status == "filed"


def test_a_retry_never_files_on_a_chart_the_person_may_not_see(clinic, django_user_model, box):
    order = owner_only(clinic)
    box.scan_prefix = ""
    box.save()
    held = file_message(scan(order.code))
    box.scan_prefix = "AAA"
    box.save()
    admin = django_user_model.objects.create_user("admin", password="x" * 12, is_staff=True)
    with pytest.raises(scans.ValidationError):
        scans.retry(held, admin, lambda person: not person.owner_only)
    assert ScanIntake.objects.get(pk=held.pk).status == "review" and not Document.objects.exists()


def test_undo_never_touches_a_document_already_on_the_chart(clinic):
    from apps.documents.services import store
    from django.core.files.uploadedfile import SimpleUploadedFile

    visit = clinic["visits"][1]
    old, _created = store(visit.person, SimpleUploadedFile("prev.png", PNG), Document.Folder.XRAY, visit=visit)
    filed = file_message(scan(clinic["order"].code))  # another file
    assert filed.status == "filed" and Document.objects.count() == 2
    scans.unlink(filed, None)
    assert Document.objects.filter(pk=old.pk).exists() and Document.objects.count() == 1


@pytest.mark.parametrize("where", ["same visit", "another visit", "another patient"])
def test_a_file_already_on_a_chart_is_held_never_reused_or_moved(clinic, where):
    from apps.documents.services import store
    from django.core.files.uploadedfile import SimpleUploadedFile

    visit = clinic["visits"][1]
    owner = {"same visit": visit, "another visit": Visit.objects.create(person=visit.person, number=2),
             "another patient": clinic["visits"][0]}[where]
    old, _created = store(owner.person, SimpleUploadedFile("prev.pdf", PDF), Document.Folder.XRAY, visit=owner)
    held = file_message(scan(clinic["order"].code))
    assert (held.status, held.reason) == ("review", "known") and Document.objects.count() == 1
    assert Document.objects.get().visit == owner and ScanOrder.objects.get(pk=clinic["order"].pk).status == "open"
    scans.unlink(held, None)  # not filed: nothing to undo
    assert Document.objects.filter(pk=old.pk, archived_at__isnull=True).exists()


def test_the_same_bytes_for_a_second_patient_wait(clinic):
    file_message(scan(clinic["order"].code))
    second = scans.new_order(clinic["visits"][0])
    held = file_message(scan(second.code, message_id="<new@lab>"))
    assert (held.status, held.reason) == ("review", "known") and Document.objects.count() == 1
    assert not Document.objects.filter(person=clinic["people"][0]).exists()


@pytest.mark.django_db(transaction=True)
def test_the_same_bytes_delivered_at_once_for_two_patients_file_once():
    orders = []
    for name in ("Ana", "Ena"):
        p = Person.objects.create(first_name=name, last_name="Paralele")
        orders.append(scans.new_order(Visit.objects.create(person=p, number=1, status=Visit.Status.BOOKED)))
    ready, errors = threading.Barrier(2, timeout=20), []

    def worker(raw):
        try:
            ready.wait()  # together, before any lock
            file_message(raw)
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)
        finally:
            connections.close_all()

    raws = [scan(o.code, message_id=f"<{o.code}@lab>") for o in orders]
    threads = [threading.Thread(target=worker, args=(r,)) for r in raws]
    for t in threads:
        t.start()
    for t in threads:
        t.join(40)
    assert not errors and Document.objects.count() == 1
    assert sorted(ScanIntake.objects.values_list("status", "reason")) == [("filed", ""), ("review", "known")]


# ---------- by the patient's name (owner, 2026-12-17: the labs will not write codes) ----------

def test_a_scan_is_filed_by_the_patients_name_without_a_code(box):
    """The lab writes only the name (any order, with or without ë/ç): the one patient with it gets the scan."""
    box.scan_prefix = ""
    box.save()
    doctor = Doctor.objects.create(name="Eda Sintetike")
    elisa = Person.objects.create(first_name="Elisë", last_name="Çela")
    make_patient(elisa)
    visit = Visit.objects.create(person=elisa, number=1, status=Visit.Status.DONE, date=date(2026, 3, 10), doctor=doctor)
    record = file_message(scan(subject="CBCT Cela Elise 12.12.2026"))
    assert record.status == "filed" and record.order.person == elisa and record.order.doctor == doctor
    doc = Document.objects.get()
    assert (doc.person, doc.visit, doc.folder) == (elisa, visit, "xray")
    assert Person.objects.count() == 1  # nobody new


def test_nobody_with_the_name_opens_a_new_patient_file_to_check(box):
    from apps.people.models import FollowUp

    record = file_message(scan(subject="Skanim Blerta Kodra", files=(("ceph.png", PNG),)))
    person = Person.objects.get(first_name="Blerta", last_name="Kodra")
    assert record.status == "filed" and record.order.person == person and record.order.visit is None
    assert hasattr(person, "patient") and Document.objects.get().person == person
    assert FollowUp.objects.filter(person=person).exists()  # "check the name and add the phone"


def test_a_wetransfer_link_is_kept_on_the_patient(box):
    blerta = Person.objects.create(first_name="Blerta", last_name="Kodra")
    make_patient(blerta)
    record = file_message(scan(subject="Blerta Kodra", files=(), body="Download: https://we.tl/t-AbC123xyz ."))
    assert record.status == "filed"
    doc = Document.objects.get()
    assert (doc.person, doc.link) == (blerta, "https://we.tl/t-AbC123xyz")


def test_a_held_scan_is_linked_by_the_patients_name(clinic, client, django_user_model):
    besa = Person.objects.create(first_name="Besa", last_name="Lidhja")
    make_patient(besa)
    held = file_message(scan("", subject="skanim"))  # no name: waits
    assert (held.status, held.reason) == ("review", "noname")
    client.force_login(django_user_model.objects.create_user("admin", password="x" * 12, is_staff=True))
    client.post(reverse("clinic:scans"), {"action": "link", "intake": held.pk, "code": "Besa Lidhja"})
    held.refresh_from_db()
    assert held.status == "filed" and held.order.person == besa and Document.objects.get().person == besa


# ---------- WeTransfer (owner, 2026-12-18: Kartela makes the patient and keeps the scan by itself) ----------

DL = "https://wetransfer.com/downloads/0cdd181a5e54e3/111cf8f2b41b20/a3a11d"
ZIP = b"PK\x03\x04" + b"synthetic 3D scan" * 1000


def transfer_mail(title="petra sintetike", lab="genti@lab.example", sender="noreply@wetransfer.com", fwd=False,
                  link=DL, message_id="<wt-1@wetransfer.com>"):
    """WeTransfer's notice as it really comes (sent straight, or forwarded by hand from the clinic's address)."""
    subject = f"{lab} sent you {title} via WeTransfer"
    domain = sender.rpartition("@")[2]
    msg = EmailMessage()
    msg["From"], msg["Subject"], msg["Message-ID"] = sender, ("Fwd: " if fwd else "") + subject, message_id
    msg["Authentication-Results"] = f"mx.example.com; dmarc=pass header.from={domain}"
    text = (f"{lab} sent you {title}\n\n1 item, 546 MB in total\nGet your files\n<{link}?t_exp=1&utm_source=wt>\n"
            f"Download link\n{link}?t_exp=1\nHelp <https://wetransfer.com/help-center?utm_source=wt>\n"
            "Legal <https://wetransfer.com/explore/legal/terms>")
    msg.set_content(text)
    msg.add_alternative(f'<p><a href="mailto:{lab}">{lab}</a> sent you {title}</p><a href="{link}?t_exp=1&amp;u=1">'
                        'Get your files</a><a href="https://wetransfer.com/?utm_source=wt">WeTransfer</a>', subtype="html")
    return msg.as_bytes()


@pytest.fixture
def wetransfer(box, monkeypatch):
    """The lab's addresses, and WeTransfer answering with a ZIP (no real network in tests)."""
    import json
    import urllib.request

    box.senders, box.scan_prefix = "noreply@wetransfer.com, genti@lab.example, reception@clinic.example", ""
    box.save()
    calls = []

    class Answer:
        def __init__(self, data, headers=None):
            self.data, self.headers = data, headers or {}

        def read(self, n=-1):
            out, self.data = (self.data, b"") if n < 0 else (self.data[:n], self.data[n:])
            return out

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    def urlopen(req, timeout=None):
        url = getattr(req, "full_url", req)
        calls.append(url)
        if url.endswith("/download"):
            body = json.loads(req.data)
            assert (body["intent"], body["recipient_id"]) == ("entire_transfer", "111cf8f2b41b20")
            return Answer(json.dumps({"direct_link": "https://download.wetransfer.example/file"}).encode())
        return Answer(ZIP, {"Content-Disposition": 'attachment; filename="wetransfer_petra-sintetike.zip"'})

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    return calls


def test_a_wetransfer_scan_makes_the_patient_and_keeps_the_zip(wetransfer, django_capture_on_commit_callbacks):
    from apps.people.models import FollowUp

    with django_capture_on_commit_callbacks(execute=True):
        record = file_message(transfer_mail())
    person = Person.objects.get(first_name="Petra", last_name="Sintetike")
    assert record.status == "filed" and record.order.person == person and hasattr(person, "patient")
    assert FollowUp.objects.filter(person=person).exists()  # "check the name and add the phone"
    link, zipped = Document.objects.order_by("pk")
    assert link.link == DL  # one link: no tracking part, not WeTransfer's help or legal pages
    assert (zipped.person, zipped.folder, zipped.content_type, zipped.size) == (person, "xray", "application/zip", len(ZIP))
    assert zipped.original_filename == "wetransfer_petra-sintetike.zip" and zipped.file.read() == ZIP
    assert set(record.documents.all()) == {link, zipped}
    assert scans.fetch_transfer(link.pk) is None and Document.objects.count() == 2  # twice: kept once


def test_a_second_wetransfer_scan_goes_to_the_same_patient(wetransfer, django_capture_on_commit_callbacks):
    petra = Person.objects.create(first_name="Petra", last_name="Sintetike")
    make_patient(petra)
    with django_capture_on_commit_callbacks(execute=True):
        first = file_message(transfer_mail())
        again = file_message(transfer_mail())  # the same e-mail read twice: nothing new
        fwd = file_message(transfer_mail(title="Petra Sintetike", sender="reception@clinic.example", fwd=True,
                                         link=DL.replace("a3a11d", "b4b22e"), message_id="<fwd-1@clinic>"))
    assert first.order.person == petra and again is None
    assert fwd.status == "filed" and fwd.order.person == petra and Person.objects.count() == 1
    assert Document.objects.filter(person=petra, link="").count() == 1  # the same ZIP bytes are kept once
    assert Document.objects.filter(person=petra).exclude(link="").count() == 2


def test_a_wetransfer_from_someone_else_waits(wetransfer):
    record = file_message(transfer_mail(lab="stranger@example.com"))
    assert (record.status, record.reason, record.detail) == ("review", "source", "stranger@example.com")
    assert not Document.objects.exists() and not Person.objects.exists() and wetransfer == []


def test_a_forwarded_email_with_a_transfer_link_and_a_lowercase_name(wetransfer, django_capture_on_commit_callbacks):
    """A lab person e-mails a WeTransfer link with only "ersi sintetike" as subject; the doctor forwards it."""
    raw = scan(sender="reception@clinic.example", subject="Fwd: ersi sintetike", files=(),
               header="mx.example.com; dmarc=pass header.from=clinic.example",
               body=f"---------- Forwarded message ---------\nFrom: Lab <x@lab.example>\nSubject: ersi sintetike\n\n{DL}")
    with django_capture_on_commit_callbacks(execute=True):
        record = file_message(raw)
    person = Person.objects.get(first_name="Ersi", last_name="Sintetike")
    assert record.status == "filed" and record.order.person == person
    assert Document.objects.filter(person=person, content_type="application/zip").count() == 1


def test_the_mailbox_asks_only_for_the_labs_mail(box, monkeypatch):
    from apps.clinic import lab
    from apps.core import secrets

    box.active, box.username, box.password_encrypted = True, "box@clinic.example", secrets.encrypt("synthetic")
    box.save()
    asked = []

    class Imap:
        def __init__(self, *a, **k):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def login(self, *a):
            pass

        def select(self, *a):
            pass

        def search(self, *args):
            asked.append(args)
            return "OK", [b""]

    monkeypatch.setattr(lab.imaplib, "IMAP4_SSL", Imap)
    lab.read_mailbox()
    from datetime import timedelta

    from django.utils import timezone

    since = lab._imap_date(timezone.localdate() - timedelta(days=14))  # opened in Gmail or not: never hidden
    assert asked == [(None, "SINCE", since, "OR", "FROM", '"scan@lab.example"', "FROM", '"bills@lab.example"')]
    assert lab._imap_date(date(2026, 3, 5)) == "5-Mar-2026"
