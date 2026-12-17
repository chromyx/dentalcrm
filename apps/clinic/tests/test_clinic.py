"""Klinika (K1–K3): register a local patient in one go, receipt numbers, the 80mm / A4 / QR printouts, staff landing."""

import io
from datetime import date
from decimal import Decimal

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from apps.audit.models import AuditLog
from apps.catalogue.models import Service
from apps.clinic import services
from apps.clinic.models import Doctor, Receipt
from apps.documents.models import Document
from apps.finance.models import Payment
from apps.finance.tests.payment_page import klinika_check_and_save
from apps.people.models import PatientProfile, Person
from apps.visits.models import Visit

pytestmark = pytest.mark.django_db
D = Decimal
DAY = date(2026, 3, 10)


@pytest.fixture
def staff(client, django_user_model):
    client.force_login(django_user_model.objects.create_user("reception", password="x" * 12))
    return client


@pytest.fixture
def doctor():
    return Doctor.objects.get(name="Gelda Lilo")  # added by migration 0002


def post(client, url=None, preventiv=False, **extra):
    """preventiv=True: the patient has a preventiv, so the price page takes taxi, food, hotel (owner, 2026-12-17)."""
    data = {"doctor": Doctor.objects.get(name="Gelda Lilo").pk,  # required since 2026-12-11
            "first_name": "Arta", "last_name": "Hoxha", "phone": "069 123 4567", "date": DAY.isoformat(),
            "currency": "ALL", "paid": "", "method": "cash", "photo_folder": "xray", "note": "",
            "row_service": [""], "row_name": ["Mbushje"], "row_teeth": ["16 26"], "row_price": ["5000"]}
    data.update(extra)
    if url is None:  # Klinika v2: the new patient first (name only is enough), then the visit
        response = client.post(reverse("clinic:register"), {**{k: v for k, v in data.items() if k in PATIENT}, "action": "visit"})
        if response.status_code != 302:
            return response
        url = response["Location"]
    if preventiv:
        from apps.quotations.models import Quotation
        Quotation.objects.create(person=Person.objects.get(pk=url.rstrip("/").rsplit("/", 1)[1]), reference="T-1")
    response = client.post(url, {**{k: v for k, v in data.items() if k not in PATIENT | PRICE}, "action": data.get("action", "pay")})
    if response.status_code != 302 or "/price/" not in response["Location"]:
        return response
    return klinika_check_and_save(client, response["Location"],
                                  {"way": "items", **{k: v for k, v in data.items() if k in PRICE}, "action": "pay"})


PATIENT = {"first_name", "last_name", "phone", "allergies"}
PRICE = {"paid", "method", "pay_by", "extra_name", "extra_price", "free", "way", "agreed_total"}


def test_new_patient_saves_patient_visit_payment_and_receipt(staff, doctor):
    response = post(staff, doctor=doctor.pk, paid="7000")
    receipt = Receipt.objects.get()
    assert response.status_code == 302 and response["Location"] == reverse("clinic:receipt", args=[receipt.pk])
    person = Person.objects.get(last_name="Hoxha")
    assert person.phone == "+355691234567" and PatientProfile.objects.filter(person=person).exists()
    visit = receipt.visit
    assert (visit.person, visit.status, visit.date, visit.doctor, visit.currency) == (person, Visit.Status.DONE, DAY, doctor, "ALL")
    item = visit.items.get()
    assert (item.name, item.teeth, item.quantity, item.unit_price) == ("Mbushje", [16, 26], 2, D("5000"))
    assert visit.total == D("10000")  # the price is per tooth
    payment = Payment.objects.get()
    assert (payment.amount, payment.currency, payment.visit, payment.date) == (D("7000"), "ALL", visit, timezone.localdate())  # the day it is paid (A1)
    assert receipt.number == "K2026-0001" and services.paid_for(visit) == D("7000")


def test_receipt_page_shows_what_is_still_owed_in_albanian(staff, doctor):
    post(staff, doctor=doctor.pk, paid="7000")
    page = staff.get(reverse("clinic:receipt", args=[Receipt.objects.get().pk])).content.decode()
    assert "10.000 Lek" in page and "3.000 Lek" in page and "Gelda Lilo" in page


def test_an_empty_price_waits_and_the_price_list_is_only_a_suggestion(staff):
    """Klinika v2: no price is never turned into the price list's price; "Calculate the total" shows it in grey."""
    zirconia = Service.objects.get(name_en="Zirconia crown")
    response = post(staff, currency="EUR", row_service=[str(zirconia.pk)], row_name=[""], row_teeth=["11"], row_price=[""])
    visit = Visit.objects.get()
    item = visit.items.get()
    assert "Write a price for every treatment" in response.content.decode()  # the price step refused to confirm
    assert item.service == zirconia and item.unit_price is None and item.name == "Kurorë zirkoni"  # Albanian
    assert visit.pricing == Visit.Pricing.AWAITING and not Receipt.objects.exists() and not Payment.objects.exists()
    page = staff.get(reverse("clinic:price", args=[visit.pk])).content.decode()
    assert f'placeholder="{zirconia.price}"' in page


def visit_page(client):
    person = services.new_patient(first_name="Arta")
    return client.get(reverse("clinic:register_for", args=[person.pk])).content.decode()


def test_quick_list_shows_albanian_names_and_falls_back_to_italian(staff):
    Service.objects.create(name_en="New thing", name_it="Cosa nuova", price=D("10"))
    page = visit_page(staff)
    assert 'value="Kurorë zirkoni"' in page and 'value="Cosa nuova"' in page
    assert 'value="Corona definitiva in zirconia"' not in page


def test_quick_buttons_show_one_button_per_albanian_name(staff):
    for it in ("Pulizia dentale", "Pulizia dei denti"):
        Service.objects.get_or_create(name_it=it, defaults={"name_en": it, "price": D("50")})
    for s in Service.objects.filter(name_it__in=["Pulizia dentale", "Pulizia dei denti"]):
        s.name_sq, s.active = "Pastrim dhëmbësh", True
        s.save()
    page = visit_page(staff)
    assert page.count('class="k-chip" data-service') and page.count(">Pastrim dhëmbësh</button>") == 1


def test_the_clinics_doctors_are_there():
    assert {"Gelda Lilo", "Eda Jemin", "Bisera Hadroviq"} <= set(Doctor.objects.values_list("name", flat=True))


def test_existing_patient_gets_the_next_visit_and_receipt(staff, doctor):
    post(staff)
    person = Person.objects.get()
    response = post(staff, reverse("clinic:register_for", args=[person.pk]), first_name="", last_name="")
    assert response.status_code == 302
    assert Person.objects.count() == 1
    assert sorted(Receipt.objects.values_list("seq", "visit__number")) == [(1, 1), (2, 2)]


@pytest.mark.parametrize("extra, message", [
    ({"first_name": ""}, "Write the patient&#x27;s name."),
    ({"row_name": [""], "row_teeth": [""], "row_price": [""]}, "at least one treatment"),
    ({"row_price": ["abc"]}, "must be a number"),
    ({"row_teeth": ["99-11"]}, "Row 1"),
])
def test_nothing_is_saved_when_something_is_missing(staff, extra, message):
    response = post(staff, **extra)
    assert response.status_code == 200 and message in response.content.decode()
    assert not Visit.objects.exists() and not Receipt.objects.exists()  # the patient (name only) may already be saved


def test_numbers_start_again_each_year(staff):
    post(staff)
    post(staff, date="2027-01-02", last_name="Dervishi")
    post(staff, date="2027-01-03", last_name="Kola")
    assert sorted(r.number for r in Receipt.objects.all()) == ["K2026-0001", "K2027-0001", "K2027-0002"]


def test_photos_go_into_the_patient_documents(staff):
    buffer = io.BytesIO()
    Image.new("RGB", (40, 30), "white").save(buffer, "PNG")
    response = post(staff, row_name=["Rëntgen"], row_teeth=[""], row_price=["0"],
                    photos=[SimpleUploadedFile("x.png", buffer.getvalue(), content_type="image/png")])
    assert response.status_code == 302
    doc = Document.objects.get()
    assert doc.folder == "xray" and doc.visit == Receipt.objects.get().visit


def test_qr_page_opens_without_login_and_is_never_indexed(client, staff):
    post(staff)
    receipt = Receipt.objects.get()
    client.logout()
    response = client.get(reverse("clinic:public_receipt", args=[receipt.token]))
    assert response.status_code == 200 and "Arta Hoxha" in response.content.decode()
    assert response["X-Robots-Tag"] == "noindex, nofollow"
    assert client.get(reverse("clinic:public_receipt", args=["wrong" + receipt.token])).status_code == 404
    receipt.public = False
    receipt.save()
    assert client.get(reverse("clinic:public_receipt", args=[receipt.token])).status_code == 404


def test_80mm_and_a4_need_a_login(client, staff):
    post(staff)
    receipt = Receipt.objects.get()
    page = staff.get(reverse("clinic:receipt_80mm", args=[receipt.pk]))
    assert page.status_code == 200 and "frame-ancestors 'self'" in page["Content-Security-Policy"]
    assert "Faleminderit" in page.content.decode()  # printed in Albanian whatever the screen language
    pdf = staff.get(reverse("clinic:invoice_pdf", args=[receipt.pk]))
    assert pdf.content[:4] == b"%PDF"
    client.logout()
    assert client.get(reverse("clinic:receipt_80mm", args=[receipt.pk])).status_code == 302
    assert client.get(reverse("clinic:invoice_pdf", args=[receipt.pk])).status_code == 302


def test_nivf_and_qr_switch_are_saved(staff):
    post(staff)
    receipt = Receipt.objects.get()
    staff.post(reverse("clinic:receipt", args=[receipt.pk]), {"nivf": "abc-123"})
    receipt.refresh_from_db()
    assert receipt.nivf == "abc-123" and receipt.public is False  # the box was left unticked


def test_qr_token_is_never_in_the_history(staff):
    post(staff)
    receipt = Receipt.objects.get()
    entries = AuditLog.objects.filter(object_repr=receipt.number)
    assert entries.exists() and all(receipt.token not in str(e.changes) for e in entries)


def test_owner_only_patients_stay_hidden(staff):
    post(staff)
    person = Person.objects.get()
    person.owner_only = True
    person.save()
    receipt = Receipt.objects.get()
    assert staff.get(reverse("clinic:receipt", args=[receipt.pk])).status_code == 404
    assert staff.get(reverse("clinic:register_for", args=[person.pk])).status_code == 404
    page = staff.get(reverse("clinic:home"), {"q": "Hoxha"}).content.decode()
    assert reverse("clinic:register_for", args=[person.pk]) not in page and "Nobody found" in page


def test_staff_land_on_klinika_and_admins_on_today(client, django_user_model):
    django_user_model.objects.create_user("reception", password="x" * 12)
    django_user_model.objects.create_user("boss", password="x" * 12, is_staff=True)
    login = reverse("accounts:login")
    assert client.post(login, {"username": "reception", "password": "x" * 12})["Location"] == reverse("clinic:home")
    client.logout()
    assert client.post(login, {"username": "boss", "password": "x" * 12})["Location"] == reverse("core:home")


def test_klinika_is_first_in_the_menu(staff):
    response = staff.get(reverse("clinic:home"))
    assert response.context["nav_items"][0].slug == "clinic" and response.context["nav_active"] == "clinic"


def test_doctors_list_is_for_admins(staff, client, django_user_model):
    assert staff.get(reverse("clinic:doctors")).status_code == 404
    client.force_login(django_user_model.objects.create_user("boss", password="x" * 12, is_staff=True))
    doctors = list(Doctor.objects.all())  # the migrations' doctors, as the page lists them
    data = {"form-TOTAL_FORMS": str(len(doctors) + 1), "form-INITIAL_FORMS": str(len(doctors))}
    for i, d in enumerate(doctors):
        data.update({f"form-{i}-id": str(d.pk), f"form-{i}-name": d.name, f"form-{i}-active": "on", f"form-{i}-order": "0"})
    n = len(doctors)
    data.update({f"form-{n}-name": "Dr. Erion Kola", f"form-{n}-active": "on", f"form-{n}-order": "1"})
    assert client.post(reverse("clinic:doctors"), data).status_code == 302
    assert Doctor.objects.order_by("order", "name").last().name == "Dr. Erion Kola" and Doctor.objects.count() == n + 1


def test_lek_in_albanian():
    from apps.quotations.templatetags.money import format_money

    assert format_money(D("384000"), "ALL", "sq") == "384.000 Lek"
    assert format_money(D("1200.5"), "EUR", "sq") == "€1.200,50"
    assert format_money(D("384000"), "ALL", "en") == "ALL 384.000"  # other languages unchanged


def test_receipt_logo_prints_black_on_white_even_from_a_white_on_pink_logo(staff):
    import base64
    import io

    from django.core.files.base import ContentFile
    from PIL import Image, ImageDraw

    from apps.clinic.views import thermal_logo
    from apps.core.models import ClinicSettings

    picture = Image.new("RGB", (400, 200), (188, 160, 164))  # the brand pink
    ImageDraw.Draw(picture).rectangle((100, 50, 300, 150), fill="white")  # the white mark
    raw = io.BytesIO()
    picture.save(raw, "PNG")
    clinic = ClinicSettings.get()
    clinic.logo.save("logo.png", ContentFile(raw.getvalue()), save=True)
    printed = Image.open(io.BytesIO(base64.b64decode(thermal_logo(clinic).split(",")[1])))
    assert printed.mode == "1" and printed.width == 290 and printed.height in (145, 146)  # cropped to the mark
    assert printed.getpixel((260, 130)) == 0  # the white mark prints black
    post(staff)
    slip = staff.get(reverse("clinic:receipt_80mm", args=[Receipt.objects.get().pk])).content.decode()
    assert 'class="logo" src="data:image/png;base64,' in slip


def test_receipt_without_a_logo_shows_the_clinic_name(staff):
    post(staff)
    slip = staff.get(reverse("clinic:receipt_80mm", args=[Receipt.objects.get().pk])).content.decode()
    assert 'class="logo"' not in slip and 'class="name"' in slip


def test_other_costs_count_in_the_total(staff, doctor):
    """Owner, 2026-12-12: taxi/hotel before Pagesa count in the total; 2026-12-17: only for preventiv patients, and no
    "final total" box (the total is the prices)."""
    from apps.finance.services import doctor_work, work_split

    post(staff, preventiv=True, paid="15500", extra_name=["Taksi", "Hotel"], extra_price=["2000", "3 500"])
    visit = Receipt.objects.get().visit
    extras = list(visit.items.filter(is_extra=True).values_list("name", "unit_price"))
    assert extras == [("Taksi", D("2000")), ("Hotel", D("3500"))]
    assert (visit.subtotal, visit.discount, visit.total) == (D("15500"), D("0"), D("15500"))
    assert work_split(visit) == {doctor: D("10000") / D("15500")}  # the taxi and hotel money stays with the clinic
    assert [i.name for i in doctor_work(doctor)] == ["Mbushje"]


def test_half_typed_costs_are_refused(staff):
    post(staff, preventiv=True, extra_name=["Taksi"], extra_price=[""])
    assert not Receipt.objects.exists()


@pytest.mark.parametrize("extra", [
    {"paid": "10001"},  # more than the 10.000 Lek visit
    {"preventiv": True, "extra_name": ["Taksi"], "extra_price": ["2000.555"]},  # three decimals would be rounded
    {"row_price": ["nan"]},
])
def test_amounts_that_would_be_saved_wrong_are_refused(staff, extra):
    post(staff, **extra)
    assert not Receipt.objects.exists() and not Payment.objects.exists()


def test_a_paid_visit_with_a_taxi_pays_the_doctor_only_for_the_treatment(staff, doctor):
    from apps.finance.services import doctors_money

    post(staff, preventiv=True, paid="12000", extra_name=["Taksi"], extra_price=["2000"])  # 10.000 Lek filling + 2.000 Lek taxi
    row = next(r for r in doctors_money()["rows"] if r["doctor"] == doctor)
    assert row["received"] == {"ALL": D("10000")}


def test_invoice_language_and_patient_layout(staff, client, settings):
    import io
    from pypdf import PdfReader

    settings.KARTELA_PUBLIC_ORIGIN = "https://dream.example.invalid"
    post(staff, paid="5000")
    receipt = Receipt.objects.get()
    preview = staff.get(reverse("clinic:receipt", args=[receipt.pk])).content
    for lang, title in (("sq", "Përmbledhja e vizitës"), ("it", "Riepilogo della visita"), ("en", "Visit summary")):
        assert f"?lang={lang}".encode() in preview
        response = staff.get(reverse("clinic:invoice_pdf", args=[receipt.pk]), {"lang": lang})
        page = PdfReader(io.BytesIO(response.content)).pages[0]
        assert title in page.extract_text()
        if lang != "sq":
            assert any(f"?lang={lang}" in str(a.get_object().get("/A")) for a in page["/Annots"])
    client.logout()
    page = client.get(reverse("clinic:public_receipt", args=[receipt.token]), {"lang": "it"})
    assert b'<html lang="it">' in page.content


def test_doctor_writes_a_note_on_each_treatment(staff, doctor):
    """Owner, 2026-12-17: a note per treatment row ("Mbushje – price – note"), shown on the patient's Visits tab."""
    post(staff, doctor=doctor.pk, paid="7000", row_service=["", ""], row_name=["Mbushje", "Pastrim"],
         row_teeth=["16", ""], row_price=["5000", "2000"], row_note=["  Mbushje e thellë, kanal i afërt ", ""])
    person = Person.objects.get(last_name="Hoxha")
    first, second = person.visits.get().items.all()
    assert (first.note, second.note) == ("Mbushje e thellë, kanal i afërt", "")
    page = staff.get(reverse("people:detail", args=[person.pk]) + "?tab=visits").content.decode()
    assert "Mbushje e thellë, kanal i afërt" in page


def test_orthodontic_visit_goes_on_the_orthodontic_chart(staff, doctor):
    """Owner, 2026-12-17: "Orthodontic visit" ticked on the visit page → one row of the patient's orthodontic chart."""
    from apps.visits.models import OrthoNote

    post(staff, doctor=doctor.pk, paid="7000", ortho="on", appliance="fixed", upper_wire="0.014 NiTi",
         lower_wire="0.016 NiTi", elastics="Class II", next_step="Change the upper wire")
    person = Person.objects.get(last_name="Hoxha")
    note = OrthoNote.objects.get(visit__person=person)
    assert (note.appliance, note.upper_wire, note.elastics, note.next_step) == ("fixed", "0.014 NiTi", "Class II",
                                                                                "Change the upper wire")
    page = staff.get(reverse("people:detail", args=[person.pk]) + "?tab=visits").content.decode()
    assert "0.016 NiTi" in page and "Change the upper wire" in page


def test_no_orthodontic_row_without_the_tick(staff, doctor):
    from apps.visits.models import OrthoNote

    post(staff, doctor=doctor.pk, paid="7000", appliance="fixed", upper_wire="0.014 NiTi")
    assert not OrthoNote.objects.exists()
