"""The one-page preventiv builder (A9c), driven through the page like the clinic uses it."""

from decimal import Decimal

import pytest
from django.urls import reverse

from apps.catalogue.models import Service
from apps.people.models import Person
from apps.quotations import totals as calc
from apps.quotations.models import Quotation, QuotationLine, QuotationText, QuotationVersion

pytestmark = pytest.mark.django_db


@pytest.fixture
def logged_in(client, django_user_model):
    client.force_login(django_user_model.objects.create_user("clinic", password="x" * 12, is_staff=True))
    return client


@pytest.fixture
def person():
    return Person.objects.create(international=True, first_name="Marta", last_name="Morales", preferred_language="en")


@pytest.fixture
def version(logged_in, person):
    logged_in.post(reverse("quotations:create", args=[person.pk]))
    return QuotationVersion.objects.get()


def svc(name):
    return Service.objects.get(name_en=name)


def save(client, version, lines=(), texts=None, action="save", **header):
    """POST the whole builder page. `lines` are dicts of row fields (id for existing rows)."""
    version.refresh_from_db()
    data = {
        "action": action, "title": version.title, "subtitle": version.subtitle, "language": version.language,
        "currency": version.currency, "valid_days": version.valid_days, "summary": version.summary,
        "discount_type": version.discount_type, "discount_value": str(version.discount_value),
        "previous_quote_amount": "", "payment_plan": version.payment_plan, "notes": version.notes, "internal_note": "",
        "option_a": "", "option_b": "", "option_c": "", "package": "",
    }
    if version.show_standard_prices:
        data["show_standard_prices"] = "on"
    for key, value in header.items():
        if value is True:
            data[key] = "on"
        elif value is False or value is None:
            data.pop(key, None)
        else:
            data[key] = str(value)
    lines = list(lines)
    data.update({"lines-TOTAL_FORMS": str(len(lines)), "lines-INITIAL_FORMS": "0", "lines-MIN_NUM_FORMS": "0", "lines-MAX_NUM_FORMS": "1000"})
    for i, row in enumerate(lines):
        for key, value in row.items():
            if value is True:
                data[f"lines-{i}-{key}"] = "on"
            elif value not in (None, False):
                data[f"lines-{i}-{key}"] = str(value)
    texts = list(texts if texts is not None else [
        {"id": t.pk, "visit_no": t.visit_no or "", "title": t.title, "body": t.body} for t in version.texts.all()])
    data.update({"texts-TOTAL_FORMS": str(len(texts)), "texts-INITIAL_FORMS": "0", "texts-MIN_NUM_FORMS": "0", "texts-MAX_NUM_FORMS": "1000"})
    for i, row in enumerate(texts):
        for key, value in row.items():
            if value is True:
                data[f"texts-{i}-{key}"] = "on"
            elif value not in (None, False, ""):
                data[f"texts-{i}-{key}"] = str(value)
    return client.post(reverse("quotations:version", args=[version.pk]), data)


def row(service=None, **kw):
    """A row as the page sends it after picking a treatment (the page fills prices from the price list)."""
    if service is not None:
        s = svc(service)
        base = {"service": s.pk, "name": s.name_en, "unit_price": s.price, "standard_price": s.standard_price or "", "quantity": 1}
        base.update(kw)
        return base
    return kw


def test_start_from_patient_file(logged_in, person):
    response = logged_in.post(reverse("quotations:create", args=[person.pk]))
    version = QuotationVersion.objects.get()
    assert response.url == reverse("quotations:version", args=[version.pk])
    html = logged_in.get(response.url).content.decode()
    assert 'id="price-data"' in html and "Save and mark as sent" in html and html.count('name="action" value="save"') == 1


def test_marzano_rebuilt_exactly(logged_in, version):
    """The clinic's Marzano preventiv: €3,480 standard → €1,590, saving €1,890 (54.3%); visit 1 €1,050, visit 2 €540."""
    whitening = Service.objects.create(name_en="Teeth whitening", name_it="Sbiancamento dentale", price=Decimal("90"), standard_price=Decimal("180"))
    cleaning = Service.objects.create(name_en="Professional cleaning", name_it="Pulizia dentale professionale", price=Decimal("30"), standard_price=Decimal("60"))
    response = save(logged_in, version, show_standard_prices=True, title="Offerta promozionale speciale", lines=[
        row("Premium titanium dental implant + abutment", quantity=3, visit_no=1),
        row("Zirconia crown", quantity=3, visit_no=2),
        row("Filling / root-canal filling", quantity=3, visit_no=1),
        {"service": whitening.pk, "name": whitening.name_en, "unit_price": "90", "standard_price": "180", "quantity": 1, "visit_no": 2},
        {"service": cleaning.pk, "name": cleaning.name_en, "unit_price": "30", "standard_price": "60", "quantity": 1, "visit_no": 1},
    ])
    assert response.status_code == 302
    version.refresh_from_db()
    r = calc.compute(version)["options"][0]
    assert (r["standard"], r["total"], r["savings"]) == (Decimal("3480.00"), Decimal("1590.00"), Decimal("1890.00"))
    assert [(v["visit"], v["amount"]) for v in r["visits"]] == [(1, Decimal("795.00")), (2, Decimal("795.00"))]
    assert set(version.texts.exclude(visit_no=None).values_list("visit_no", flat=True)) == {1, 2}  # visit sections added

    from apps.quotations import pdf
    version.language = "it"
    version.save()
    html = pdf.render_html(version)
    assert "€ 3.480" in html and "€ 1.590" in html and "€ 1.890" in html  # subtotal, total, discount
    assert html.count("€ 795") >= 2  # half under each visit section


def test_edit_rows_change_price_remove_and_teeth(logged_in, version):
    save(logged_in, version, lines=[row("Zirconia crown", teeth="14-24", quantity=8, visit_no=2), row("Metal-ceramic crown", quantity=2)])
    crown, metal = version.lines.order_by("order")
    assert crown.teeth == [14, 13, 12, 11, 21, 22, 23, 24] and crown.quantity == 8
    save(logged_in, version, lines=[
        {"id": crown.pk, "service": crown.service_id, "name": crown.name, "teeth": "14-24", "quantity": 8, "unit_price": "140", "standard_price": "300", "visit_no": 2},
        {"id": metal.pk, "service": metal.service_id, "name": metal.name, "quantity": 2, "unit_price": "90", "DELETE": True},
    ])
    crown.refresh_from_db()
    assert crown.unit_price == Decimal("140") and crown.price_changed
    assert not QuotationLine.objects.filter(pk=metal.pk).exists()
    assert svc("Zirconia crown").price == Decimal("150")  # price list untouched


def test_nothing_is_saved_when_one_row_is_wrong(logged_in, version):
    """A treatment written by hand needs its price (changed 2026-10-26: "Write your own" is allowed)."""
    response = save(logged_in, version, title="Changed title", lines=[row("Zirconia crown"), {"service": "own", "name": "Whitening"}])
    assert response.status_code == 200 and "Nothing was saved" in response.content.decode()
    version.refresh_from_db()
    assert not version.lines.exists() and version.title != "Changed title"


def test_options_by_letter(logged_in, version):
    save(logged_in, version, option_a="Metal-ceramic", option_b="Zirconia", lines=[
        row("Premium titanium dental implant + abutment", quantity=4),
        row("Metal-ceramic crown", quantity=12, option="A"),
        row("Zirconia crown", quantity=12, option="B"),
    ])
    a, b = calc.compute(version)["options"]
    assert (a["label"], a["total"], b["label"], b["total"]) == ("Metal-ceramic", Decimal("2280.00"), "Zirconia", Decimal("3000.00"))
    # clearing option B's name removes the option; its treatment then belongs to every option
    lines = [{"id": l.pk, "service": l.service_id, "name": l.name, "quantity": l.quantity, "unit_price": l.unit_price,
              "standard_price": l.standard_price or "", "option": "A" if l.option and l.option.label == "Metal-ceramic" else ""}
             for l in version.lines.select_related("option")]
    save(logged_in, version, option_a="Metal-ceramic", lines=lines)
    assert version.options.count() == 1


def test_discount_validation(logged_in, version):
    response = save(logged_in, version, discount_type="percent", discount_value="150", lines=[row("Zirconia crown")])
    assert response.status_code == 200
    assert not version.lines.exists()


def test_save_and_send_locks_and_creates_pdf(logged_in, version):
    save(logged_in, version, action="save_send", lines=[row("Zirconia crown", quantity=2)])
    version.refresh_from_db()
    assert version.status == "sent" and version.pdf
    html = logged_in.get(reverse("quotations:version", args=[version.pk])).content.decode()
    assert 'id="builder"' not in html and 'value="revise"' in html


def test_save_and_preview_opens_pdf(logged_in, version):
    response = save(logged_in, version, action="save_preview", lines=[row("Zirconia crown")])
    assert response.url == reverse("quotations:pdf", args=[version.pk])


def test_suggestion_button_saves_and_adds_text(logged_in, version):
    from apps.catalogue.models import TextBlock

    save(logged_in, version, lines=[row("Zirconia crown", quantity=21)])  # €3,150 > €3,000
    block = TextBlock.objects.get(kind="included")
    line = version.lines.get()
    save(logged_in, version, add_block=block.pk, title="Kept title", lines=[
        {"id": line.pk, "service": line.service_id, "name": line.name, "quantity": 21, "unit_price": "150", "standard_price": "300"}])
    version.refresh_from_db()
    assert version.title == "Kept title" and version.texts.filter(source=block).exists()


def test_texts_edit_and_remove(logged_in, version):
    texts = [{"id": t.pk, "visit_no": "", "title": t.title, "body": t.body} for t in version.texts.all()]
    texts[0]["body"] = "Edited for this patient"
    texts[1]["DELETE"] = True
    texts.append({"title": "Warranty", "body": "5 years on crowns."})
    save(logged_in, version, texts=texts, lines=[row("Zirconia crown")])
    assert QuotationText.objects.filter(body="Edited for this patient").exists()
    assert version.texts.filter(title="Warranty").exists() and version.texts.count() == len(texts) - 1


def test_package_added_on_save(logged_in, version):
    from apps.catalogue.models import Package
    package = Package.objects.create(name="All-on-4")
    package.lines.create(service=svc("Premium titanium dental implant + abutment"), quantity=4, visit_no=1)
    save(logged_in, version, package=package.pk)
    assert version.lines.get().quantity == 4


def test_cannot_edit_locked_version(logged_in, version):
    save(logged_in, version, action="save_send", lines=[row("Zirconia crown")])
    save(logged_in, version, lines=[{"name": "Sneaky", "unit_price": "1", "quantity": 1}])
    assert not QuotationLine.objects.filter(name="Sneaky").exists()


def test_accept_revise_and_list(logged_in, version):
    save(logged_in, version, action="save_send", lines=[row("Zirconia crown")])
    logged_in.post(reverse("quotations:version", args=[version.pk]), {"action": "accept", "accepted_on": "2026-10-25", "note": "Phone"})
    version.refresh_from_db()
    assert version.status == "accepted"
    response = logged_in.post(reverse("quotations:version", args=[version.pk]), {"action": "revise"})
    v2 = QuotationVersion.objects.get(version_no=2)
    assert response.url == reverse("quotations:version", args=[v2.pk])
    assert v2.display_ref in logged_in.get(reverse("quotations:list")).content.decode()


def test_discard_draft_archives_first_version(logged_in, version):
    logged_in.post(reverse("quotations:version", args=[version.pk]), {"action": "discard"})
    assert not Quotation.objects.exists() and Quotation.all_objects.exists()


def test_timeline_and_search_show_preventiv(logged_in, version, person):
    save(logged_in, version, action="save_send", lines=[row("Zirconia crown")])
    html = logged_in.get(reverse("people:detail", args=[person.pk])).content.decode()
    assert "Preventiv sent" in html and version.quotation.reference in html
    assert version.quotation.reference in logged_in.get(reverse("people:search"), {"q": version.quotation.reference}).content.decode()


def test_money_formatting():
    from apps.quotations.templatetags.money import format_money

    assert format_money(Decimal("2707.5"), "EUR", "it") == "€ 2.707,50"
    assert format_money(Decimal("2707.5"), "EUR", "en") == "€2,707.50"
    assert format_money(Decimal("2707.5"), "EUR", "it", cents=False) == "€ 2.708"
    assert format_money(Decimal("270750"), "ALL", "en") == "ALL 270.750"


def test_delete_restore_and_actions_at_the_top(logged_in, version):
    from apps.quotations import services as qs
    from apps.quotations.models import Quotation

    url = reverse("quotations:version", args=[version.pk])
    head = logged_in.get(url).content.decode().split('class="qb-grid"')[0]
    assert "PDF preview" in head and 'value="discard"' in head  # draft: preview and delete at the top
    qs.add_service_line(version, Service.objects.get(name_en="Zirconia crown"), 2)
    qs.mark_sent(version)
    head = logged_in.get(url).content.decode().split('class="qb-grid"')[0]
    assert 'value="revise"' in head and reverse("quotations:pdf", args=[version.pk]) in head
    quotation = version.quotation
    response = logged_in.post(reverse("quotations:archive", args=[quotation.pk]))
    assert response.status_code == 302 and not Quotation.objects.filter(pk=quotation.pk).exists()
    tab = logged_in.get(reverse("people:detail", args=[quotation.person_id]), {"tab": "preventivs"}).content.decode()
    assert "1 deleted preventiv" in tab
    logged_in.post(reverse("quotations:archive", args=[quotation.pk]), {"restore": "1"})
    assert Quotation.objects.filter(pk=quotation.pk).exists()


def test_deleting_a_draft_version_goes_back_to_the_sent_one(logged_in, version):
    from apps.quotations import services as qs

    qs.add_service_line(version, Service.objects.get(name_en="Zirconia crown"), 2)
    qs.mark_sent(version)
    draft = qs.revise(version)
    response = logged_in.post(reverse("quotations:version", args=[draft.pk]), {"action": "discard"})
    assert response.url.endswith(reverse("quotations:version", args=[version.pk]))
    assert version.quotation.versions.count() == 1


def test_switching_language_on_the_page_translates_everything(logged_in, version):
    """The page sends its rows back in the old language; after saving, everything from the library is in the new one."""
    save(logged_in, version, lines=[row("Zirconia crown", quantity=2, visit_no=1)])
    line = version.lines.get()
    page_rows = [{"id": line.pk, "service": line.service_id, "name": line.name, "quantity": 2, "unit_price": line.unit_price, "visit_no": 1}]
    save(logged_in, version, lines=page_rows, language="it")
    version.refresh_from_db()
    line.refresh_from_db()
    assert version.language == "it" and version.title == "Preventivo odontoiatrico"
    assert line.name == line.service.name_it
    for text in version.texts.select_related("source"):
        assert text.title == (text.source.title_it if text.source else "Prima visita"), text.title
    save(logged_in, version, lines=[{**page_rows[0], "name": line.name}], language="en")  # and back
    line.refresh_from_db()
    version.refresh_from_db()
    assert line.name == line.service.name_en and version.title == "Treatment quotation"


def test_deleted_preventiv_is_kept_6_hours_then_removed(logged_in, version):
    from datetime import timedelta

    from django.utils import timezone

    from apps.quotations import services
    from apps.visits.models import Visit

    quotation = version.quotation
    visit = Visit.objects.create(person=quotation.person, number=1, quotation_version=version)
    logged_in.post(reverse("quotations:archive", args=[quotation.pk]))
    quotation = Quotation.all_objects.get(pk=quotation.pk)
    assert quotation.is_archived
    tab = logged_in.get(reverse("people:detail", args=[quotation.person_id]), {"tab": "preventivs"}).content.decode()
    assert "Removed for good at" in tab
    assert services.purge_deleted(now=timezone.now() + timedelta(hours=5)) == 0  # still restorable
    assert services.purge_deleted(now=timezone.now() + timedelta(hours=6, minutes=1)) == 1
    assert not Quotation.all_objects.filter(pk=quotation.pk).exists()
    assert not QuotationVersion.objects.filter(pk=version.pk).exists()
    visit.refresh_from_db()
    assert visit.quotation_version is None  # the visit stays, only the link goes


def test_one_click_answer_from_today(logged_in, version):
    from apps.quotations import services

    save(logged_in, version, lines=[row("Zirconia crown")])
    services.mark_sent(version)
    today = logged_in.get(reverse("core:home")).content.decode()
    assert 'class="btn small yes"' in today and "Patient declined this preventiv?" in today
    r = logged_in.post(reverse("quotations:version", args=[version.pk]),
                       {"action": "accept", "accepted_on": "2026-10-26", "next": reverse("core:home")})
    assert r.status_code == 302 and r.url == reverse("core:home")
    version.refresh_from_db()
    assert version.status == "accepted"
    r = logged_in.post(reverse("quotations:version", args=[version.pk]), {"action": "decline", "note": "", "next": "https://evil.example/"})
    assert r.url.startswith("/")  # never sent to another site


def test_write_your_own_treatment_with_standard_and_promo_price(logged_in, version):
    save(logged_in, version, lines=[row("Zirconia crown", quantity=3),
                                    {"service": "own", "name": "Gum treatment", "quantity": 2, "standard_price": "100", "unit_price": "60"}])
    own = version.lines.get(service=None)
    assert (own.name, own.quantity, own.unit_price, own.standard_price) == ("Gum treatment", 2, Decimal("60.00"), Decimal("100.00"))
    version.refresh_from_db()
    r = calc.compute(version)["options"][0]
    assert version.show_standard_prices  # new preventivi use the promotional layout
    assert r["savings"] == r["standard"] - r["total"] and r["savings_pct"] == (r["savings"] * 100 / r["standard"]).quantize(Decimal("0.1"))
    page = logged_in.get(reverse("quotations:version", args=[version.pk])).content.decode()
    assert "promo-block" in page and "Write your own" in page


def test_own_treatment_needs_a_name(logged_in, version):
    r = save(logged_in, version, lines=[{"service": "own", "name": "", "quantity": 1, "unit_price": "50"}])
    assert r.status_code == 200 and "Write your own" in r.content.decode() and not version.lines.exists()


def test_pdf_language_flag_saves_builder_and_previews(logged_in, version):
    for code in ("sq", "it", "en"):
        result = save(logged_in, version, action=f"save_preview_{code}", lines=[row("Zirconia crown")])
        assert result.url == reverse("quotations:pdf", args=[version.pk])
        version.refresh_from_db()
        assert version.language == code
        assert not version.is_locked
