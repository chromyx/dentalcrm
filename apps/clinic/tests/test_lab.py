"""1.5 lab mailbox and lab bill (docs/PLAN_LAB_EMAIL.md)."""

from datetime import date
from decimal import Decimal as D
from email.message import EmailMessage

import pytest
from django.urls import reverse
from weasyprint import HTML

from apps.clinic.lab import file_message
from apps.clinic.models import LabMailbox, LabMessage
from apps.documents.models import Document
from apps.finance import lab_bill
from apps.finance.models import ClinicCost
from apps.people.models import Person

pytestmark = pytest.mark.django_db
PDF = HTML(string="<p>Skanim</p>").write_pdf()


def mail(subject, sender="lab@example.com", message_id="<1@lab>", checked=True):
    msg = EmailMessage()
    msg["From"], msg["Subject"], msg["Message-ID"] = sender, subject, message_id
    if checked:
        msg["Authentication-Results"] = "mx.google.com; dkim=pass header.i=@example.com; spf=pass; dmarc=pass (p=NONE)"
    msg.set_content("Scan online: https://we.tl/t-abc123 .")
    msg.add_attachment(PDF, maintype="application", subtype="pdf", filename="ceph.pdf")
    msg.add_attachment(b"solid scan", maintype="application", subtype="octet-stream", filename="upper.stl")
    return msg.as_bytes()


@pytest.fixture
def box():
    b = LabMailbox.get()
    b.senders = "Lab@Example.com, other@lab.al"
    b.save()
    return b


def test_lab_mail_is_filed_on_the_patient_once(box):
    arta = Person.objects.create(first_name="Arta", last_name="Skanimi")
    record = file_message(mail("Skanimi Arta"))
    assert record.person == arta and not record.new_file and record.files == 1 and record.links == 1
    assert record.skipped == "upper.stl"  # 3D files are not kept yet: named, never lost silently
    assert Document.objects.filter(person=arta, folder=Document.Folder.XRAY).count() == 2  # the PDF and the link
    assert file_message(mail("Skanimi Arta")) is None  # the same e-mail twice: once
    assert file_message(mail("Skanimi Arta", sender="someone@else.com", message_id="<2@lab>")) is None
    assert file_message(mail("Skanimi Arta", message_id="<5@lab>", checked=False)) is None  # a faked "From"


def test_unknown_name_opens_a_new_file_and_two_matches_wait(box):
    record = file_message(mail("Blerina Re", message_id="<3@lab>"))
    assert record.new_file and record.person.first_name == "Blerina" and hasattr(record.person, "patient")
    Person.objects.create(first_name="Ana", last_name="Dyfishi")
    Person.objects.create(first_name="Ana", last_name="Dyfishi")
    record = file_message(mail("Ana Dyfishi", message_id="<4@lab>"))
    assert record.person is None and record.files == 0  # never guessed


def test_lab_settings_are_owner_only_and_keep_the_password_out_of_sight(client, django_user_model, box):
    client.force_login(django_user_model.objects.create_user("admin", password="x" * 12, is_staff=True))
    assert client.get(reverse("clinic:lab")).status_code in (403, 404)
    client.force_login(django_user_model.objects.create_superuser("owner", password="x" * 12))
    client.post(reverse("clinic:lab"), {"active": "on", "host": "imap.gmail.com", "username": "lab@dream.al",
                                        "senders": "lab@example.com", "password": "app-pass-1234"})
    box.refresh_from_db()
    assert box.ready and box.password == "app-pass-1234" and "app-pass-1234" not in client.get(reverse("clinic:lab")).content.decode()


def test_lab_bill_lines_are_checked_then_saved_as_clinic_costs(client, django_user_model):
    text = "Laboratori Dentar\n05.03.2026 Arta Skanimi kurore zirkoni 16 12.000\n07.03.2026 Ben Ura protezë 8.500 L\nTotali 20.500"
    lines, total = lab_bill.parse(text)
    assert [(r["date"], r["amount"]) for r in lines] == [(date(2026, 3, 5), D("12000.00")), (date(2026, 3, 7), D("8500.00"))]
    assert total == D("20500.00") and "kurore zirkoni 16" in lines[0]["description"]

    client.force_login(django_user_model.objects.create_user("admin", password="x" * 12, is_staff=True))
    bill = HTML(string="<pre>" + text + "</pre>").write_pdf()
    from django.core.files.uploadedfile import SimpleUploadedFile

    client.post(reverse("finance:lab_bill"), {"pdf": SimpleUploadedFile("bill.pdf", bill, "application/pdf")})
    page = client.get(reverse("finance:lab_bill")).content.decode()
    assert "12000.00" in page and "20500.00" in page
    assert ClinicCost.objects.count() == 0  # nothing before Save
    client.post(reverse("finance:lab_bill"), {"action": "save", "bill_date": "2026-03-31", "kind": "Laborator",
                                              "supplier": "Laboratori Dentar", "number": "2026/3", "total": "20500",
                                              "currency": "ALL", "date": ["2026-03-05", "2026-03-07", ""],
                                              "description": ["kurore", "protezë", ""], "reference": ["", "", ""],
                                              "amount": ["12000", "8500", ""], "choice": ["new", "new", "new"]})
    costs = list(ClinicCost.objects.order_by("date"))
    assert [(c.amount, c.kind, c.status) for c in costs] == [(D("12000"), "Laborator", "planned"),
                                                             (D("8500"), "Laborator", "planned")]  # L1b: not paid yet
    assert costs[0].document.name.startswith("lab-bills/")
    assert client.get(reverse("finance:cost_document", args=[costs[0].pk])).status_code == 200
