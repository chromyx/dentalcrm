"""Visits (A9b): numbering, this patient's prices, filling in from a preventiv, the automatic tag, the visit PDF."""

from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone

from apps.people import auto_tags
from apps.catalogue.models import Service
from apps.people.models import Person
from apps.people.services import timeline
from apps.quotations import services as quotes
from apps.quotations import totals as calc
from apps.visits import pdf, services
from apps.visits.models import Visit, VisitItem

pytestmark = pytest.mark.django_db
D = Decimal
IMPLANT = "Premium titanium dental implant + abutment"
METAL = "Metal-ceramic crown"
ZIRCONIA = "Zirconia crown"


def svc(name):
    return Service.objects.get(name_en=name)


@pytest.fixture
def logged_in(client, django_user_model):
    client.force_login(django_user_model.objects.create_user("clinic", password="x" * 12, is_staff=True))
    return client


@pytest.fixture
def person():
    return Person.objects.create(first_name="Michele", last_name="Fortuno", preferred_language="it")


def michele(person, discount_percent=None):
    """4 implants €300 on visit 1, 11 metal-ceramic €90 on visit 2 = €2,190; sent."""
    version = quotes.create_quotation(person)
    quotes.add_service_line(version, svc(IMPLANT), 4, visit_no=1)
    quotes.add_service_line(version, svc(METAL), visit_no=2, teeth=quotes.parse_teeth("15-25 36"))
    if discount_percent:
        version.discount_type, version.discount_value = "percent", D(discount_percent)
        version.save()
    quotes.mark_sent(version)
    return version


class TestFromPreventiv:
    def test_one_visit_per_preventiv_visit_with_the_same_treatments_and_amounts(self, person):
        version = michele(person)
        v1, v2 = services.plan_from_quotation(version)
        assert (v1.number, v2.number) == (1, 2)
        assert v1.status == v2.status == Visit.Status.PROJECTED and v1.date is None
        assert [(i.name, i.quantity, i.unit_price) for i in v1.items.all()] == [(svc(IMPLANT).tr("name", "it"), 4, D("300.00"))]
        assert v2.items.get().teeth == quotes.parse_teeth("15-25 36")
        assert (v1.total, v2.total) == (D("1200.00"), D("990.00"))
        assert v1.quotation_version == version

    def test_only_once(self, person):
        version = michele(person)
        services.plan_from_quotation(version)
        with pytest.raises(ValidationError):
            services.plan_from_quotation(version)

    def test_discount_is_carried_so_visit_totals_match_the_preventiv(self, person):
        version = michele(person, discount_percent="7")
        visits = services.plan_from_quotation(version)
        printed = calc.compute(version)["options"][0]
        assert [v.total for v in visits] == [x["amount"] for x in printed["visits"]]
        assert sum(v.total for v in visits) == printed["total"]

    def test_draft_cannot_fill_visits(self, person):
        version = quotes.create_quotation(person)
        quotes.add_service_line(version, svc(IMPLANT), 2)
        with pytest.raises(ValidationError):
            services.plan_from_quotation(version)

    def test_with_options_the_accepted_one_is_used(self, person):
        version = quotes.create_quotation(person)
        a = version.options.create(label="A", order=0)
        b = version.options.create(label="B", order=1)
        quotes.add_service_line(version, svc(IMPLANT), 4)
        quotes.add_service_line(version, svc(METAL), 12, option=a)
        quotes.add_service_line(version, svc(ZIRCONIA), 12, option=b)
        quotes.mark_sent(version)
        with pytest.raises(ValidationError):
            services.plan_from_quotation(version)  # which option? not decided yet
        quotes.accept(version, option=b)
        (visit,) = services.plan_from_quotation(version)
        names = [i.service_id for i in visit.items.all()]
        assert names == [svc(IMPLANT).pk, svc(ZIRCONIA).pk]
        assert visit.total == calc.compute(version)["options"][1]["total"]

    def test_numbers_continue_after_existing_visits(self, person):
        Visit.objects.create(person=person, number=1, status=Visit.Status.DONE, date=date(2026, 5, 1))
        v1, v2 = services.plan_from_quotation(michele(person))
        assert (v1.number, v2.number) == (2, 3)


class TestPatientPrices:
    def test_price_offered_on_a_preventiv_wins_over_the_price_list(self, person):
        version = quotes.create_quotation(person)
        line = quotes.add_service_line(version, svc(IMPLANT), 2)
        line.unit_price = D("250")
        line.save()
        quotes.mark_sent(version)
        data = services.price_data(person, "EUR", Service.objects.filter(pk__in=[svc(IMPLANT).pk, svc(METAL).pk]))
        assert data[str(svc(IMPLANT).pk)]["price"] == "250.00" and data[str(svc(IMPLANT).pk)]["own"]
        assert D(data[str(svc(METAL).pk)]["price"]) == svc(METAL).price and not data[str(svc(METAL).pk)]["own"]

    def test_drafts_do_not_count(self, person):
        version = quotes.create_quotation(person)
        line = quotes.add_service_line(version, svc(IMPLANT), 1)
        line.unit_price = D("1")
        line.save()
        assert services.patient_prices(person, "EUR") == {}


class TestScreens:
    def post_visit(self, client, person, **extra):
        data = {"v-number": 1, "v-status": "booked", "v-date": "2026-11-08", "v-end_date": "", "v-currency": "EUR",
                "v-discount": "0", "v-notes": "", "v-internal_note": "",
                "items-TOTAL_FORMS": 2, "items-INITIAL_FORMS": 0, "items-MIN_NUM_FORMS": 0, "items-MAX_NUM_FORMS": 1000,
                "items-0-service": svc(METAL).pk, "items-0-teeth": "14-16", "items-0-unit_price": "",
                "items-1-service": svc(IMPLANT).pk, "items-1-unit_price": "80", "items-1-quantity": "1"}
        data.update(extra)
        return client.post(reverse("visits:create", args=[person.pk]), data)

    def test_new_visit_fills_patient_price_and_teeth_and_shows_the_tag(self, logged_in, person):
        response = self.post_visit(logged_in, person)
        assert response.status_code == 302 and response.url.endswith("?tab=visits")
        visit = Visit.objects.get(person=person)
        crown, guard = visit.items.all()
        assert (crown.quantity, crown.teeth, crown.unit_price) == (3, [16, 15, 14], svc(METAL).price)
        assert (guard.name, guard.amount) == (svc(IMPLANT).tr("name", "it"), D("80.00"))
        assert "visit_booked" in auto_tags.current_keys(person)
        page = logged_in.get(reverse("people:detail", args=[person.pk]))
        assert "Visit booked" in page.content.decode()  # the automatic tag, set when the visit was saved

    def test_booked_needs_a_date_and_nothing_is_saved(self, logged_in, person):
        response = self.post_visit(logged_in, person, **{"v-date": ""})
        assert response.status_code == 200 and "needs a date" in response.content.decode()
        assert not Visit.objects.exists()

    def test_mark_done_removes_the_tag_and_shows_on_the_timeline(self, logged_in, person):
        visit = Visit.objects.create(person=person, number=1, status=Visit.Status.BOOKED, date=timezone.localdate())
        logged_in.post(reverse("visits:done", args=[visit.pk]))
        visit.refresh_from_db()
        assert visit.status == Visit.Status.DONE and visit.done_at is not None
        assert set(person.tags.values_list("key", flat=True)) == {"treatment_done"}
        assert "visit_done" in [i["kind"] for i in timeline(person)]

    def test_edit_changes_and_removes_rows(self, logged_in, person):
        visit = Visit.objects.create(person=person, number=1, date=date(2026, 11, 8))
        item = VisitItem.objects.create(visit=visit, name="Cleaning", unit_price=D("40"))
        logged_in.post(reverse("visits:edit", args=[visit.pk]), {
            "v-number": 1, "v-status": "projected", "v-date": "2026-11-08", "v-currency": "EUR", "v-discount": "10",
            "items-TOTAL_FORMS": 2, "items-INITIAL_FORMS": 1, "items-MIN_NUM_FORMS": 0, "items-MAX_NUM_FORMS": 1000,
            "items-0-id": item.pk, "items-0-name": "Cleaning", "items-0-unit_price": "40", "items-0-quantity": "1", "items-0-DELETE": "on",
            "items-1-service": svc(METAL).pk, "items-1-unit_price": "150", "items-1-quantity": "1",
        })
        visit.refresh_from_db()
        assert [i.service_id for i in visit.items.all()] == [svc(METAL).pk] and visit.total == D("140.00")

    def test_plan_button_on_the_preventiv(self, logged_in, person):
        version = michele(person)
        page = logged_in.get(reverse("quotations:version", args=[version.pk])).content.decode()
        assert reverse("visits:plan", args=[version.pk]) in page
        response = logged_in.post(reverse("visits:plan", args=[version.pk]))
        assert response.status_code == 302 and person.visits.count() == 2
        assert "Visit 1" in logged_in.get(reverse("quotations:version", args=[version.pk])).content.decode()

    def test_today_lists_upcoming_and_overdue_visits(self, logged_in, person):
        today = timezone.localdate()
        Visit.objects.create(person=person, number=1, status=Visit.Status.BOOKED, date=today - timedelta(days=2))
        Visit.objects.create(person=person, number=2, status=Visit.Status.BOOKED, date=today + timedelta(days=3))
        Visit.objects.create(person=person, number=3, status=Visit.Status.PROJECTED, date=today + timedelta(days=60))
        found = services.for_today()
        assert [v.number for v in found["to_update"]] == [1] and [v.number for v in found["upcoming"]] == [2]
        assert "date passed" in logged_in.get(reverse("core:home")).content.decode()

    def test_archived_visit_leaves_the_tag_and_tab(self, logged_in, person):
        visit = Visit.objects.create(person=person, number=1, date=date(2026, 11, 8))
        logged_in.post(reverse("visits:archive", args=[visit.pk]))
        assert not person.tags.exists() and Visit.all_objects.filter(pk=visit.pk).exists()


class TestPdf:
    def test_italian_done_visit(self, person):
        (v1, _v2) = services.plan_from_quotation(michele(person))
        services.mark_done(v1)
        html = pdf.render_html(v1)
        assert "Trattamenti eseguiti" in html and "€ 1.200" in html and "Prima visita" in html
        assert pdf.render_pdf(v1)[:4] == b"%PDF"

    def test_english_planned_visit_with_discount(self, person):
        _v1, v2 = services.plan_from_quotation(michele(person, discount_percent="10"))
        html = pdf.render_html(v2, "en")
        assert "Planned treatments" in html and "Discount" in html and "€891" in html

    def test_pdf_screen(self, logged_in, person):
        visit = Visit.objects.create(person=person, number=1, date=date(2026, 11, 8))
        response = logged_in.get(reverse("visits:pdf", args=[visit.pk]))
        assert response["Content-Type"] == "application/pdf" and "Visit1-Michele_Fortuno.pdf" in response["Content-Disposition"]


def test_purging_sample_data_removes_sample_visits(person):
    sample = Person.objects.create(first_name="Sample", is_sample=True)
    visit = Visit.objects.create(person=sample, number=1, is_sample=True)
    VisitItem.objects.create(visit=visit, name="x")
    real = Visit.objects.create(person=person, number=1)
    call_command("purge_sample_data", "--yes")
    assert list(Visit.all_objects.all()) == [real] and not VisitItem.objects.exists()
