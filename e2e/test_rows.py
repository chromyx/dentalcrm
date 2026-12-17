"""Treatment rows (static/js/rows.js), found in the rehearsal of 2026-12-15."""
from django.urls import reverse
from playwright.sync_api import expect

from apps.clinic.models import Doctor
from apps.people.models import Person
from apps.quotations import services as quotes
from apps.visits.models import Visit, VisitItem


def test_a_visit_with_a_hand_written_treatment_can_get_another(owner, live_server):
    person = Person.objects.create(first_name="Arta", last_name="Prova")
    visit = Visit.objects.create(person=person, number=1, doctor=Doctor.objects.first(), currency="ALL")
    VisitItem.objects.create(visit=visit, name="Mbushje", quantity=1, unit_price=5000)
    owner.goto(live_server.url + reverse("visits:edit", args=[visit.pk]))
    owner.click("#add-row")
    expect(owner.locator("#rows .qb-row")).to_have_count(2)


def test_the_row_sum_is_in_the_preventivs_currency(owner, live_server):
    version = quotes.create_quotation(Person.objects.create(first_name="Arta", last_name="Prova"))
    owner.goto(live_server.url + reverse("quotations:version", args=[version.pk]))
    owner.select_option("select[name=currency]", "ALL")
    row = owner.locator("#rows .qb-row").first
    row.locator("select[name$=-service]").select_option("own")
    row.locator(".qty-input").fill("2")
    row.locator(".price-input").fill("9000")
    expect(row.locator(".r-sum")).to_contain_text("18,000 Lek")
    expect(row.locator(".r-sum")).not_to_contain_text("€")
