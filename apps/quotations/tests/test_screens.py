"""The preventiv builder driven through its pages, like the clinic will use it."""

from decimal import Decimal

import pytest
from django.urls import reverse

from apps.catalogue.models import Service
from apps.people.models import Person
from apps.quotations.models import Quotation, QuotationLine, QuotationVersion

pytestmark = pytest.mark.django_db


@pytest.fixture
def logged_in(client, django_user_model):
    client.force_login(django_user_model.objects.create_user("clinic", password="x" * 12, is_staff=True))
    return client


@pytest.fixture
def person():
    return Person.objects.create(first_name="Marta", last_name="Morales", preferred_language="en")


@pytest.fixture
def version(logged_in, person):
    logged_in.post(reverse("quotations:create", args=[person.pk]))
    return QuotationVersion.objects.get()


def act(client, version, action, **data):
    return client.post(reverse("quotations:version", args=[version.pk]), {"action": action, **data})


def test_start_from_patient_file(logged_in, person):
    html = logged_in.get(reverse("people:detail", args=[person.pk]), {"tab": "preventivs"}).content.decode()
    assert reverse("quotations:create", args=[person.pk]) in html
    response = logged_in.post(reverse("quotations:create", args=[person.pk]))
    version = QuotationVersion.objects.get()
    assert response.url == reverse("quotations:version", args=[version.pk])
    assert version.quotation.reference.endswith("-MM")


def test_build_with_teeth_override_price_and_send(logged_in, version):
    crown = Service.objects.get(name_en="Zirconia crown")
    act(logged_in, version, "add_service", service=crown.pk, quantity=1, teeth_text="14-24", visit_no=2)
    line = QuotationLine.objects.get()
    assert (line.quantity, line.teeth) == (8, [14, 13, 12, 11, 21, 22, 23, 24])

    prefix = f"l{line.pk}"
    act(logged_in, version, "line", line=line.pk, **{
        f"{prefix}-name": line.name, f"{prefix}-description": "", f"{prefix}-teeth_text": "14-24",
        f"{prefix}-quantity": 8, f"{prefix}-unit_price": "140", f"{prefix}-standard_price": "300", f"{prefix}-visit_no": 2,
    })
    line.refresh_from_db()
    assert line.unit_price == Decimal("140") and line.price_changed
    crown.refresh_from_db()
    assert crown.price == Decimal("150")  # price list untouched

    html = logged_in.get(reverse("quotations:version", args=[version.pk])).content.decode()
    assert "€1,120.00" in html  # 8 × 140, English formatting

    act(logged_in, version, "send")
    version.refresh_from_db()
    assert version.status == "sent" and version.is_locked
    locked_html = logged_in.get(reverse("quotations:version", args=[version.pk])).content.decode()
    assert 'name="action" value="line"' not in locked_html and "Revise" in locked_html


def test_bad_teeth_shows_error_and_adds_nothing(logged_in, version):
    crown = Service.objects.get(name_en="Zirconia crown")
    response = act(logged_in, version, "add_service", service=crown.pk, quantity=1, teeth_text="14-36")
    assert response.status_code == 200 and b"one arch" in response.content
    assert not QuotationLine.objects.exists()


def test_custom_line_discount_and_custom_plan(logged_in, version):
    act(logged_in, version, "add_custom", name="Whitening", unit_price="200", quantity=1)
    act(logged_in, version, "pricing", discount_type="percent", discount_value="10", previous_quote_amount="")
    act(logged_in, version, "payment", payment_plan="custom", label_0="Deposit", amount_0="50", label_1="At visit", amount_1="100")
    html = logged_in.get(reverse("quotations:version", args=[version.pk])).content.decode()
    assert "€180.00" in html and "t add up to the total." in html
    assert act(logged_in, version, "send").status_code == 302
    version.refresh_from_db()
    assert version.status == "draft"  # refused: 50 + 100 ≠ 180
    act(logged_in, version, "payment", payment_plan="custom", label_0="Deposit", amount_0="50", label_1="At visit", amount_1="130")
    act(logged_in, version, "send")
    version.refresh_from_db()
    assert version.status == "sent"


def test_percentage_over_100_refused(logged_in, version):
    response = act(logged_in, version, "pricing", discount_type="percent", discount_value="150")
    assert response.status_code == 200
    version.refresh_from_db()
    assert version.discount_type == "none"


def test_options_texts_and_accept(logged_in, version):
    act(logged_in, version, "option_add", label="Option A")
    act(logged_in, version, "option_add", label="Option B")
    a, b = version.options.all()
    metal = Service.objects.get(name_en="Metal-ceramic crown")
    crown = Service.objects.get(name_en="Zirconia crown")
    act(logged_in, version, "add_service", service=metal.pk, quantity=12, option=a.pk)
    act(logged_in, version, "add_service", service=crown.pk, quantity=12, option=b.pk)
    act(logged_in, version, "text_add", title="Warranty", body="5 years on crowns.")
    assert version.texts.filter(title="Warranty").exists()
    act(logged_in, version, "send")
    act(logged_in, version, "accept", accepted_on="2026-10-25", note="Phone")  # no option chosen
    version.refresh_from_db()
    assert version.status == "sent"
    act(logged_in, version, "accept", accepted_on="2026-10-25", option=b.pk, note="Phone")
    version.refresh_from_db()
    assert version.status == "accepted" and version.accepted_option == b


def test_revise_creates_v2_and_list_shows_current(logged_in, version):
    act(logged_in, version, "add_custom", name="Cleaning", unit_price="50", quantity=1)
    act(logged_in, version, "send")
    response = act(logged_in, version, "revise")
    v2 = QuotationVersion.objects.get(version_no=2)
    assert response.url == reverse("quotations:version", args=[v2.pk])
    html = logged_in.get(reverse("quotations:list")).content.decode()
    assert v2.display_ref in html and "Draft" in html


def test_cannot_edit_locked_version_by_posting(logged_in, version):
    act(logged_in, version, "add_custom", name="Cleaning", unit_price="50", quantity=1)
    act(logged_in, version, "send")
    act(logged_in, version, "add_custom", name="Sneaky", unit_price="1", quantity=1)
    assert not QuotationLine.objects.filter(name="Sneaky").exists()


def test_discard_draft_archives_first_version(logged_in, version):
    act(logged_in, version, "discard")
    assert not Quotation.objects.exists() and Quotation.all_objects.exists()


def test_timeline_and_search_show_preventiv(logged_in, version, person):
    act(logged_in, version, "add_custom", name="Cleaning", unit_price="50", quantity=1)
    act(logged_in, version, "send")
    html = logged_in.get(reverse("people:detail", args=[person.pk])).content.decode()
    assert "Preventiv sent" in html and version.quotation.reference in html
    assert version.quotation.reference in logged_in.get(reverse("people:search"), {"q": version.quotation.reference}).content.decode()


def test_money_formatting():
    from apps.quotations.templatetags.money import format_money

    assert format_money(Decimal("2707.5"), "EUR", "it") == "€ 2.707,50"
    assert format_money(Decimal("2707.5"), "EUR", "en") == "€2,707.50"
    assert format_money(Decimal("270750"), "ALL", "en") == "ALL 270.750"
