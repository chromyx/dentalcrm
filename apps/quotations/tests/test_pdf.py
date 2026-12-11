"""Preventiv PDF: created once on sending, never changed; Italian/English; long lists; drafts are marked."""

import io
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.urls import reverse
from PIL import Image
from weasyprint import HTML

from apps.catalogue.models import Service
from apps.core.models import ClinicSettings
from apps.people.models import FollowUp, Person
from apps.quotations import pdf, services
from apps.quotations import totals as calc
from apps.quotations.templatetags.money import format_money

pytestmark = pytest.mark.django_db


@pytest.fixture
def logged_in(client, django_user_model):
    client.force_login(django_user_model.objects.create_user("clinic", password="x" * 12, is_staff=True))
    return client


def michele(language="it"):
    version = services.create_quotation(Person.objects.create(international=True, first_name="Michele", last_name="Fortuno", preferred_language=language))
    services.add_service_line(version, Service.objects.get(name_en="Premium titanium dental implant + abutment"), 4, visit_no=1)
    services.add_service_line(version, Service.objects.get(name_en="Metal-ceramic crown"), visit_no=2,
                              teeth=services.parse_teeth("15-25 36"))
    return version


def test_italian_layout_numbers_and_labels():
    html = pdf.render_html(michele("it"))
    assert "Paziente" in html and "Totale" in html and "Rif." in html and "Descrizione prestazione" in html
    assert "<s>€ 700</s>" in html and "€ 1.200" in html and "€ 990" in html and "€ 2.190" in html  # standard crossed out, promo totals
    assert ",00" not in html  # whole euros by default
    assert "15, 14, 13, 12, 11, 21, 22, 23, 24, 25, 36" in html
    assert "Michele Fortuno" in html and "DDC" in html


def test_english_layout():
    html = pdf.render_html(michele("en"))
    assert "Patient" in html and "Total" in html and "€2,190" in html and "Treatment description" in html


def test_cents_can_be_shown():
    clinic = ClinicSettings.get()
    clinic.pdf_show_cents = True
    clinic.save()
    assert "€ 2.190,00" in pdf.render_html(michele("it"))


def test_sending_stores_pdf_once_and_it_never_changes(logged_in):
    version = michele()
    services.mark_sent(version)
    version.refresh_from_db()
    assert version.pdf.name.startswith("quotations/") and version.pdf.name.endswith(".pdf")
    original = version.pdf.open("rb").read()
    assert original.startswith(b"%PDF")

    service = Service.objects.get(name_en="Metal-ceramic crown")
    service.price = Decimal("120")
    service.save()
    clinic = ClinicSettings.get()
    clinic.name = "Renamed clinic"
    clinic.save()

    response = logged_in.get(reverse("quotations:pdf", args=[version.pk]))
    assert b"".join(response.streaming_content) == original
    download = logged_in.get(reverse("quotations:pdf", args=[version.pk]), {"download": 1})
    assert download["Content-Disposition"].startswith("attachment;") and "DDC" in download["Content-Disposition"]


def test_draft_preview_is_marked_and_not_stored(logged_in):
    version = michele()
    assert "BOZZA" in pdf.render_html(version, draft=True)
    response = logged_in.get(reverse("quotations:pdf", args=[version.pk]))
    assert response.status_code == 200 and response.content.startswith(b"%PDF")
    assert "DRAFT-" in response["Content-Disposition"]
    version.refresh_from_db()
    assert not version.pdf


def test_if_the_pdf_fails_nothing_is_sent(monkeypatch):
    version = michele()

    def broken(*args, **kwargs):
        raise ValidationError("PDF engine failed")

    monkeypatch.setattr(pdf, "render_pdf", broken)
    with pytest.raises(ValidationError):
        services.mark_sent(version)
    version.refresh_from_db()
    assert version.status == "draft" and not version.is_locked and not FollowUp.objects.exists()


def test_long_preventiv_breaks_into_pages_without_error():
    version = michele()
    crown = Service.objects.get(name_en="Zirconia crown")
    for i in range(60):
        line = services.add_service_line(version, crown, 1, visit_no=1 + i % 2)
        services.update_line(line, description=f"Line {i}")
    document = HTML(string=pdf.render_html(version)).render()
    assert len(document.pages) >= 2


def test_missing_optional_details_still_render():
    person = Person.objects.create(international=True, social_handle="only.a.handle")
    version = services.create_quotation(person)
    version.texts.all().delete()
    version.title = ""
    version.save()
    services.add_custom_line(version, "Cleaning", Decimal("50"))
    html = pdf.render_html(version)
    assert "only.a.handle" in html and "Preventivo" in html  # falls back to the default title
    assert pdf.render_pdf(version).startswith(b"%PDF")


def test_options_and_earlier_quote_on_pdf():
    version = michele()
    a = services.add_option(version, "Opzione A")
    services.add_service_line(version, Service.objects.get(name_en="Zirconia crown"), 2, option=a)
    version.previous_quote_amount = Decimal("5000")
    version.save()
    html = pdf.render_html(version)
    assert "Opzione A" in html and html.count('class="tot"') == 1
    assert "Preventivo fornito in precedenza" in html


def test_logo_is_embedded_not_linked():
    from django.core.files.uploadedfile import SimpleUploadedFile

    buf = io.BytesIO()
    Image.new("RGB", (20, 10), "#967E80").save(buf, "PNG")
    clinic = ClinicSettings.get()
    clinic.logo.save("logo.png", SimpleUploadedFile("logo.png", buf.getvalue()), save=True)
    assert 'src="data:image/png;base64,' in pdf.render_html(michele())


def test_pdf_needs_login(client):
    version = michele()
    assert client.get(reverse("quotations:pdf", args=[version.pk])).status_code == 302


def test_safe_filename():
    version = services.create_quotation(Person.objects.create(international=True, first_name="José", last_name="O'Brien / Ä"))
    name = pdf.filename(version)
    assert name.endswith("-Jose_O_Brien_A.pdf") and "/" not in name


def test_every_pdf_names_the_patient_ends_with_quality_and_warranty_and_splits_50_50():
    from apps.catalogue.models import TextBlock

    version = michele()
    version.texts.filter(source__kind__in=["materials", "warranty"]).delete()  # even when removed from this preventiv
    html = pdf.render_html(version)
    assert "Michele Fortuno" in html
    quality, warranty = (TextBlock.objects.get(kind=k).title_it for k in ("materials", "warranty"))
    assert html.index(quality) < html.index(warranty) and html.rindex(warranty) > html.index("alla prima visita")
    assert "alla prima visita" in html and "alla seconda visita" in html and "(50%)" in html


def test_payment_note_says_half_at_each_visit_with_the_amounts():
    version = michele()
    r = calc.compute(version)["options"][0]
    cents = ClinicSettings.get().pdf_show_cents
    half = format_money(r["plan"][0]["amount"], "EUR", "it", cents=cents)
    html = pdf.render_html(version)
    note = html.split('class="body pay-note"')[1].split("</div>")[0]
    assert note.count(half) == 2 and format_money(r["total"], "EUR", "it", cents=cents) in note


def test_every_preventiv_pdf_ends_with_the_warranty_pdf(tmp_path, settings):
    import io

    from django.core.files.base import ContentFile
    from pypdf import PdfReader, PdfWriter

    from apps.core.models import ClinicSettings

    blank = PdfWriter()
    for _ in range(2):
        blank.add_blank_page(595, 842)
    buf = io.BytesIO()
    blank.write(buf)
    clinic = ClinicSettings.get()
    clinic.warranty_pdf.save("warranty-test.pdf", ContentFile(buf.getvalue()), save=True)
    version = michele()
    without = len(PdfReader(io.BytesIO(pdf.HTML(string=pdf.render_html(version)).write_pdf())).pages)
    assert len(PdfReader(io.BytesIO(pdf.render_pdf(version))).pages) == without + 2
    clinic.warranty_pdf.storage.delete(clinic.warranty_pdf.name)  # lost file: the preventiv is still made
    assert len(PdfReader(io.BytesIO(pdf.render_pdf(version))).pages) == without


def test_every_preventiv_ends_with_the_whole_price_list():
    html = pdf.render_html(michele("it"))
    tail = html[html.index('class="price-list"'):]
    assert "Listino prezzi" in tail and "Rialzo del seno mascellare" in tail and "€ 800" in tail
    assert "Non incluso nell'offerta" in tail and "Non incluso se non menzionato nell'offerta" in tail
    assert "€ 300 <span class=\"unit\">/ grammo</span>" in tail and "/ seduta" in tail
    assert "Studio implantare" not in tail  # always included: no price to show


def test_price_list_in_english_and_only_active_treatments():
    Service.objects.filter(name_en="Sinus lift").update(active=False)
    tail = pdf.render_html(michele("en")).split('class="price-list"', 1)[1]
    assert "Price list" in tail and "Bone graft" in tail and "Not included in the offer" in tail and "/ gram" in tail
    assert "Sinus lift" not in tail.replace("Mini sinus lift", "")


def test_preventiv_page_saves_only_with_the_save_button(logged_in):
    version = michele("it")
    html = logged_in.get(reverse("quotations:version", args=[version.pk])).content.decode()
    assert "autosave: true" not in html and "refreshPrices: true" in html and "Not saved yet" in html


def test_price_list_comes_after_the_preventiv_and_before_the_warranty():
    import io

    from pypdf import PdfReader

    ClinicSettings.objects.all().delete()
    ClinicSettings.get()  # a new install starts with the clinic's warranty PDF
    pages = [p.extract_text() for p in PdfReader(io.BytesIO(pdf.render_pdf(michele("it")))).pages]
    first_list = next(i for i, t in enumerate(pages) if "LISTINO PREZZI" in t)
    first_warranty = next(i for i, t in enumerate(pages) if "DRM-IMP" in t)
    assert "garanzia" in "".join(pages[:first_list]).lower()  # the warranty text stays in the preventiv
    assert 0 < first_list < first_warranty


def test_first_page_follows_the_clinic_model():
    """Logo and title, patient row, treatments by arch with real and discounted unit prices, then the summary box."""
    version = michele("it")
    version.valid_days = 30
    version.save()
    services.add_service_line(version, Service.objects.get(name_en="Zirconia crown"), 2, teeth=services.parse_teeth("11 21"))
    html = pdf.render_html(version)
    page1 = html.split('class="rest"', 1)[0]
    assert "Preventivo odontoiatrico" in page1
    for label in ("Paziente", "Data", "Valido fino al", "Descrizione prestazione", "Quantità", "Prezzo standard", "Prezzo promo", "Totale"):
        assert label in page1, label
    assert "Arcata superiore" in page1 and "Arcata inferiore" not in page1  # 15-25 and 36 is both arches: no heading
    assert "<s>€ 700</s>" in page1 and "€ 300" in page1  # standard and promo price per unit on each line
    # standard 4 x 700 + 11 x 90 + 2 x 300 = 4.390; total 1.200 + 990 + 300 = 2.490; saving 1.900
    assert "Valore standard" in page1 and "€ 4.390" in page1 and "Risparmio" in page1 and "€ 1.900" in page1 and "€ 2.490" in page1
    assert "Subtotale" not in page1  # no discount on the whole preventiv
    assert "valido per 30 giorni" in page1
    rest = html.split('class="rest"', 1)[1]
    assert "Termini e condizioni" in rest and "Riepilogo e condizioni" in rest and "Firma del paziente" in rest
    assert rest.index("Garanzia") > rest.index("Riepilogo e condizioni")  # the warranty text comes last


def test_own_treatment_shows_standard_and_promo_price():
    """Owner, 2026-11-27: an orthodontic appliance typed by hand, standard 3800 and promo 1800, needs both on the PDF row."""
    version = services.create_quotation(Person.objects.create(international=True, first_name="Anna", last_name="Neri"))
    line = services.add_custom_line(version, "Apparecchio ortodontico", Decimal("1800"))
    services.update_line(line, standard_price=Decimal("3800"))
    page1 = pdf.render_html(version).split('class="rest"', 1)[0]
    row = page1.split("Apparecchio ortodontico", 1)[1].split("</tr>", 1)[0]
    assert "<s>€ 3.800</s>" in row and row.count("€ 1.800") == 2  # promo per unit and line total
    assert "Valore standard" in page1 and "Risparmio" in page1 and "€ 2.000" in page1


def test_free_lines_and_country_from_phone():
    version = michele("it")
    person = version.quotation.person
    person.phone = "+39 345 123 4567"
    person.save()
    services.add_service_line(version, Service.objects.get(name_en__startswith="Implant study"), 1)
    page1 = pdf.render_html(version).split('class="rest"', 1)[0]
    assert "Gratis" in page1 and "Italia" in page1


def test_hidden_standard_prices_stay_hidden_on_page_one():
    version = michele("it")
    services.add_service_line(version, Service.objects.get(name_en="Zirconia crown"), 1)  # standard €300 in the price list
    version.show_standard_prices = False
    version.save()
    page1 = pdf.render_html(version).split('class="rest"', 1)[0]
    assert "€ 700" not in page1  # the implant's standard price


def test_failed_save_keeps_not_saved_note_and_leave_question(logged_in):
    version = michele()
    html = logged_in.get(reverse("quotations:version", args=[version.pk])).content.decode()
    assert 'class="save-bar"' in html and "Leave without saving?" in html
    response = logged_in.post(reverse("quotations:version", args=[version.pk]), {"action": "save"})  # missing form data
    assert response.status_code == 200 and 'class="save-bar dirty"' in response.content.decode()


def test_reviews_and_location_link_at_the_end():
    clinic = ClinicSettings.get()
    clinic.google_maps_url = "https://www.google.com/maps/place/Dream+Dental"
    clinic.save()
    rest = pdf.render_html(michele("it")).split('class="rest"', 1)[1].split('class="price-list"', 1)[0]
    assert 'href="https://www.google.com/maps/place/Dream+Dental"' in rest and "recensioni e posizione su Google Maps" in rest
    clinic.google_maps_url = ""
    clinic.save()
    assert "Google Maps" not in pdf.render_html(michele("it")).split('class="rest"', 1)[1]
