"""Preventiv arithmetic and rules, checked against the clinic's own example preventivs."""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.utils import timezone

from apps.catalogue.models import Package, Service, TextBlock
from apps.core.models import ClinicSettings, ExchangeRate
from apps.people.models import FollowUp, Lead, Person
from apps.quotations import services
from apps.quotations import totals as calc
from apps.quotations.models import Quotation, QuotationVersion

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def person():
    return Person.objects.create(international=True, first_name="Michele", last_name="Fortuno")


@pytest.fixture
def version(person):
    return services.create_quotation(person)


def svc(name):
    return Service.objects.get(name_en=name)


IMPLANT = "Premium titanium dental implant + abutment"
ZIRCONIA = "Zirconia crown"
METAL = "Metal-ceramic crown"


class TestReference:
    def test_style_and_uniqueness(self, person):
        when = timezone.localdate()
        ref = services.next_reference(person)
        assert ref == f"DDC{when:%m%y}-MF"
        Quotation.objects.create(person=person, reference=ref)
        assert services.next_reference(person) == f"DDC{when:%m%y}-MF2"

    def test_accents_and_missing_names(self):
        assert services.next_reference(Person.objects.create(international=True, first_name="Élodie", last_name="Ölçer")).endswith("-EO")
        assert services.next_reference(Person.objects.create(international=True, social_handle="giulia_b")).endswith("-G")


class TestTeeth:
    @pytest.mark.parametrize("text,expected", [
        ("14-24", [14, 13, 12, 11, 21, 22, 23, 24]),
        ("36, 46", [36, 46]),
        ("44-34", [44, 43, 42, 41, 31, 32, 33, 34]),
        ("16 16 15", [16, 15]),
        ("", []),
    ])
    def test_parse(self, text, expected):
        assert services.parse_teeth(text) == expected

    @pytest.mark.parametrize("text", ["19", "14-36", "abc", "5"])
    def test_invalid(self, text):
        with pytest.raises(ValidationError):
            services.parse_teeth(text)

    def test_teeth_set_quantity(self, version):
        line = services.add_service_line(version, svc(ZIRCONIA), teeth=services.parse_teeth("14-24"))
        assert line.quantity == 8


class TestTotalsFromClinicExamples:
    def test_michele_fortuno_two_visits(self, version):
        """4 implants €300 + 11 metal-ceramic €90 = €2,190; visit 1 €1,200, visit 2 €990."""
        services.add_service_line(version, svc(IMPLANT), 4, visit_no=1)
        services.add_service_line(version, svc(METAL), 11, visit_no=2)
        assert version.payment_plan == "split"  # new preventivi: half at the first visit, half at the second
        r = calc.compute(version)["options"][0]
        assert [p["amount"] for p in r["plan"]] == [D("1095.00"), D("1095.00")]
        version.payment_plan = "by_visit"  # an old per-visit plan: now half and half too (clinic's rule, 2026-10-26)
        r = calc.compute(version)["options"][0]
        assert r["total"] == D("2190.00")
        assert [(v["visit"], v["amount"]) for v in r["visits"]] == [(1, D("1095.00")), (2, D("1095.00"))]
        assert [p["amount"] for p in r["plan"]] == [D("1095.00"), D("1095.00")]

    def test_marta_morales_50_50(self, version):
        """3 implants + 14 zirconia = €3,000 paid 50/50."""
        services.add_service_line(version, svc(IMPLANT), 3)
        services.add_service_line(version, svc(ZIRCONIA), 14)
        version.payment_plan = "split"
        version.save()
        r = calc.compute(version)["options"][0]
        assert r["total"] == D("3000.00")
        assert [p["amount"] for p in r["plan"]] == [D("1500.00"), D("1500.00")]

    def test_marin_options_a_and_b(self, version):
        """Shared: 4 implants €300 + 4 abutments €75 + bar €300 + included study; A: 12 metal €90; B: 12 zirconia €150."""
        services.add_service_line(version, svc(IMPLANT), 4, visit_no=1)
        services.add_service_line(version, svc("Prosthetic abutment"), 4, visit_no=1)
        bar = services.add_service_line(version, svc("Titanium bar / support structure"), 1, visit_no=2)
        services.update_line(bar, unit_price=D("300"))  # this patient's price, not the list's €250
        services.add_service_line(version, svc("Implant study + 3D scan + treatment planning"), 1)
        a = services.add_option(version, "Option A – metal-ceramic")
        b = services.add_option(version, "Option B – zirconia")
        services.add_service_line(version, svc(METAL), 12, option=a, visit_no=2)
        services.add_service_line(version, svc(ZIRCONIA), 12, option=b, visit_no=2)
        version.previous_quote_amount = D("5045")
        version.save()
        ra, rb = calc.compute(version)["options"]
        assert ra["total"] == D("2880.00") and rb["total"] == D("3600.00")
        assert ra["previous_saving"] == D("2165.00") and rb["previous_saving"] == D("1445.00")
        assert [v["amount"] for v in ra["visits"] if v["visit"]] == [D("1440.00"), D("1440.00")]
        assert [v["amount"] for v in rb["visits"] if v["visit"]] == [D("1800.00"), D("1800.00")]
        bar.refresh_from_db()
        assert bar.price_changed

    def test_mirko_standard_vs_promo(self, version):
        """8 implants (std €700, promo €300) + 12 fillings (80/40) + 8 zirconia (300/150): €8,960 → €4,080."""
        services.add_service_line(version, svc(IMPLANT), 8)
        services.add_service_line(version, svc("Filling / root-canal filling"), 12)
        services.add_service_line(version, svc(ZIRCONIA), 8)
        version.show_standard_prices = True
        version.save()
        r = calc.compute(version)["options"][0]
        assert (r["standard"], r["total"], r["savings"]) == (D("8960.00"), D("4080.00"), D("4880.00"))

    def test_francesco_difference_must_be_a_visible_discount(self, version):
        """His PDF listed €4,200 of lines but a €4,000 price: here that difference is an explicit discount."""
        services.add_service_line(version, svc(IMPLANT), 2)
        services.add_service_line(version, svc(ZIRCONIA), 24)
        version.discount_type, version.discount_value = "amount", D("200")
        version.save()
        r = calc.compute(version)["options"][0]
        assert (r["subtotal"], r["discount"], r["total"]) == (D("4200.00"), D("200.00"), D("4000.00"))


class TestTotalsRules:
    def test_percent_discount_rounds_and_visits_still_add_up(self, version):
        services.add_service_line(version, svc(IMPLANT), 1, visit_no=1)   # 300
        services.add_service_line(version, svc(METAL), 1, visit_no=2)     # 90
        version.discount_type, version.discount_value = "percent", D("7")
        version.save()
        r = calc.compute(version)["options"][0]
        assert r["discount"] == D("27.30") and r["total"] == D("362.70")
        assert sum(v["amount"] for v in r["visits"]) == r["total"]

    def test_discount_never_exceeds_subtotal(self, version):
        services.add_service_line(version, svc(METAL), 1)
        version.discount_type, version.discount_value = "amount", D("999")
        version.save()
        assert calc.compute(version)["options"][0]["total"] == D("0.00")

    def test_odd_split_puts_the_cent_on_the_last_payment(self, version):
        line = services.add_service_line(version, svc(METAL), 1)
        services.update_line(line, unit_price=D("100.01"))
        version.payment_plan = "split"
        version.save()
        assert [p["amount"] for p in calc.compute(version)["options"][0]["plan"]] == [D("50.01"), D("50.00")]

    def test_custom_plan_must_add_up(self, version):
        services.add_service_line(version, svc(METAL), 10)  # 900
        version.payment_plan = "custom"
        version.installments = [{"label": "Deposit", "amount": "200"}, {"label": "Visit 1", "amount": "600"}]
        version.save()
        assert calc.compute(version)["plan_ok"] is False
        with pytest.raises(ValidationError):
            services.mark_sent(version)
        version.installments[1]["amount"] = "700"
        version.save()
        assert calc.compute(version)["plan_ok"] is True

    def test_included_lines_cost_nothing(self, version):
        services.add_service_line(version, svc("Immediate loading protocol"), 1)
        services.add_service_line(version, svc(METAL), 1)
        assert calc.compute(version)["options"][0]["total"] == D("90.00")


class TestCurrency:
    def test_lek_preventiv_converts_once_with_frozen_rate(self, version):
        ExchangeRate.objects.create(all_per_eur=D("98.5"))
        services.change_currency(version, "ALL")
        line = services.add_service_line(version, svc(METAL), 1)
        assert line.unit_price == D("8865")  # 90 × 98.5, whole lek
        ExchangeRate.objects.create(all_per_eur=D("120"))  # later rate change
        line2 = services.add_service_line(version, svc(METAL), 1)
        assert line2.unit_price == D("8865")  # still the preventiv's frozen rate
        assert calc.compute(version)["options"][0]["total"] == D("17730")

    def test_switching_back_to_eur_converts_prices(self, version):
        ExchangeRate.objects.create(all_per_eur=D("100"))
        services.add_service_line(version, svc(METAL), 1)
        services.change_currency(version, "ALL")
        assert version.lines.get().unit_price == D("9000")
        services.change_currency(version, "EUR")
        assert version.lines.get().unit_price == D("90.00")

    def test_lek_needs_a_rate(self, version):
        version.currency = "ALL"
        version.save()
        with pytest.raises(ValidationError):
            services.add_service_line(version, svc(METAL), 1)


class TestLifeCycle:
    def test_no_automatic_follow_up_by_default(self, version):
        """Decided 2026-10-25: follow-ups are planned by hand."""
        services.add_service_line(version, svc(METAL), 2)
        services.mark_sent(version)
        assert ClinicSettings.get().followup_after_quote_days == 0 and not FollowUp.objects.exists()

    def test_send_locks_freezes_and_plans_follow_up_once(self, version):
        settings_row = ClinicSettings.get()
        settings_row.followup_after_quote_days = 2  # the rule still works if the clinic switches it on
        settings_row.save()
        lead = Lead.objects.create(person=version.quotation.person)
        services.add_service_line(version, svc(METAL), 2)
        services.mark_sent(version)
        version.refresh_from_db()
        assert version.status == "sent" and version.is_locked and version.totals["options"][0]["total"] == "180.00"
        assert version.valid_until == timezone.localdate() + timedelta(days=7)
        follow_up = FollowUp.objects.get()
        assert follow_up.due_on == timezone.localdate() + timedelta(days=ClinicSettings.get().followup_after_quote_days)
        lead.refresh_from_db()
        assert lead.stage == "quote_sent"
        with pytest.raises(ValidationError):
            services.add_service_line(version, svc(METAL), 1)
        with pytest.raises(ValidationError):
            services.mark_sent(version)
        assert FollowUp.objects.count() == 1

    def test_cannot_send_empty(self, version):
        with pytest.raises(ValidationError):
            services.mark_sent(version)

    def test_revise_keeps_old_version_untouched(self, version):
        line = services.add_service_line(version, svc(ZIRCONIA), 10)
        services.mark_sent(version)
        v2 = services.revise(version)
        new_line = v2.lines.get()
        services.update_line(new_line, unit_price=D("140"))
        services.mark_sent(v2)
        version.refresh_from_db()
        line.refresh_from_db()
        assert line.unit_price == D("150.00") and version.totals["options"][0]["total"] == "1500.00"
        assert version.status == "replaced" and v2.status == "sent" and v2.version_no == 2
        assert v2.display_ref.endswith(" v2")

    def test_revise_only_newest_and_only_locked(self, version):
        with pytest.raises(ValidationError):
            services.revise(version)
        services.add_service_line(version, svc(METAL), 1)
        services.mark_sent(version)
        services.revise(version)
        with pytest.raises(ValidationError):
            services.revise(version)

    def test_accept_with_option_and_decline(self, version):
        a = services.add_option(version, "A")
        services.add_service_line(version, svc(METAL), 1, option=a)
        b = services.add_option(version, "B")
        services.add_service_line(version, svc(ZIRCONIA), 1, option=b)
        with pytest.raises(ValidationError):
            services.accept(version)  # still a draft
        services.mark_sent(version)
        with pytest.raises(ValidationError):
            services.accept(version)  # which option?
        services.accept(version, option=b, note="Confirmed on WhatsApp")
        assert version.status == "accepted" and version.accepted_option == b

    def test_expiry_is_automatic_and_idempotent(self, version):
        services.add_service_line(version, svc(METAL), 1)
        services.mark_sent(version)
        QuotationVersion.objects.filter(pk=version.pk).update(valid_until=timezone.localdate() - timedelta(days=1))
        assert services.expire_overdue() == 1
        assert services.expire_overdue() == 0
        version.refresh_from_db()
        assert version.status == "expired"

    def test_duplicate_makes_new_reference(self, version):
        services.add_service_line(version, svc(METAL), 3)
        copy = services.duplicate(version)
        assert copy.quotation.reference != version.quotation.reference and copy.lines.get().quantity == 3

    def test_default_texts_and_language_switch(self, version):
        assert version.texts.count() == TextBlock.objects.filter(default_on=True).count()
        services.add_service_line(version, svc(ZIRCONIA), 1)
        assert version.lines.get().name == "Corona definitiva in zirconia"  # person prefers Italian
        assert version.title == "Preventivo odontoiatrico"
        services.change_language(version, "en")
        assert version.lines.get().name == "Zirconia crown" and version.title == "Treatment quotation"
        assert version.texts.filter(title="Materials and quality").exists()

    def test_custom_line_saved_to_price_list(self, version):
        services.add_custom_line(version, "Faccetta in E-max", D("220"), 2, save_to_list=True)
        assert Service.objects.get(name_it="Faccetta in E-max").price == D("220")

    def test_package_fills_lines(self, version):
        package = Package.objects.create(name="All-on-4")
        package.lines.create(service=svc(IMPLANT), quantity=4, visit_no=1)
        package.lines.create(service=svc(ZIRCONIA), quantity=12, visit_no=2)
        services.add_package(version, package)
        assert calc.compute(version)["options"][0]["total"] == D("3000.00")

    def test_threshold_suggests_included_services_text(self, version):
        services.add_service_line(version, svc(ZIRCONIA), 10)
        assert not services.suggested_texts(version, calc.compute(version))
        services.add_service_line(version, svc(ZIRCONIA), 11)  # 3,150 > 3,000
        assert [b.kind for b in services.suggested_texts(version, calc.compute(version))] == ["included"]

    def test_included_services_without_their_own_threshold_follow_the_clinic_setting(self, version):
        from apps.catalogue.models import TextBlock
        from apps.core.models import ClinicSettings

        block = TextBlock.objects.get(kind="included")
        block.suggest_above = None
        block.save()
        clinic = ClinicSettings.get()
        clinic.included_services_threshold = Decimal("4000")
        clinic.save()
        services.add_service_line(version, svc(ZIRCONIA), 21)  # 3,150: under the clinic's 4,000
        assert not services.suggested_texts(version, calc.compute(version))
        services.add_service_line(version, svc(ZIRCONIA), 10)  # 4,650
        assert services.suggested_texts(version, calc.compute(version)) == [block]


def test_purging_sample_data_removes_sample_preventivs_with_their_versions():
    from django.core.management import call_command

    sample = Person.objects.create(international=True, first_name="Sample", last_name="One", is_sample=True)
    version = services.create_quotation(sample)
    services.add_service_line(version, Service.objects.get(name_en="Zirconia crown"), 2)
    services.mark_sent(version)
    services.revise(version)
    real = Person.objects.create(international=True, first_name="Real", last_name="Patient")
    real_version = services.create_quotation(real)
    call_command("purge_sample_data", "--yes")
    assert list(Quotation.all_objects.all()) == [real_version.quotation]
    assert QuotationVersion.objects.count() == 1
