"""DREAM DENTAL CLINIC's own setup, for a test copy, demos and the test suite (KT2, PLAN_KARTELA_BASE).

Since KT2 a new clinic starts clean: the data migrations that once put DREAM's doctors, price list, preventiv texts,
warranty PDF, Google Maps link and Meta campaign groups into every database do nothing on a new database. On DREAM's
own database they ran long ago, so DREAM keeps everything. This command rebuilds the same things on an empty copy by
running those migrations' own functions, in their original order, plus DREAM's clinic settings.

Safe twice, and safe on DREAM's live database: everything is get-or-create, and the clinic settings are only
filled while the clinic has no name yet.
"""

import importlib

from django.apps import apps as django_apps
from django.core.management.base import BaseCommand

# (migration module, function): the order the migrations ran in on DREAM's database.
STEPS = [
    ("apps.catalogue.migrations.0002_clinic_price_list", "seed"),
    ("apps.catalogue.migrations.0004_link_visit_texts", "forwards"),
    ("apps.catalogue.migrations.0005_warranty_text", "add"),
    ("apps.core.migrations.0010_seed_warranty_pdf", "seed"),
    ("apps.core.migrations.0013_clinic_google_maps", "fill"),
    ("apps.marketing.migrations.0003_campaign_groups", "seed"),
    ("apps.marketing.migrations.0004_fixed_cost_per_lead", "dream_dental_it"),
    ("apps.marketing.migrations.0005_it_spent_before_553", "correct"),
    ("apps.marketing.migrations.0006_every_lead", "drop_553"),
    ("apps.catalogue.migrations.0007_clinic_price_list_2026_11", "add"),
    ("apps.catalogue.migrations.0009_albanian_service_names", "fill"),
    ("apps.clinic.migrations.0002_first_doctor", "add"),
    ("apps.clinic.migrations.0003_more_doctors", "add"),
]

# DREAM's clinic settings where they differ from a new clinic's (Kartela's defaults are local: Albania, lek).
CLINIC = {
    "name": "DREAM DENTAL CLINIC",
    "default_phone_region": "IT",
    "default_currency": "EUR",
    "international_part": True,
    "quote_reference_prefix": "DDC",
    "pdf_header_color": "#967E80",
    "pdf_section_color": "#F4E9EC",
    "pdf_total_color": "#EDE1D8",
}


def seed_dream(warranty_pdf=True):
    from apps.audit import recorder
    from apps.core.models import ClinicSettings

    with recorder.system():
        clinic = ClinicSettings.get()
        if not clinic.name:
            for field, value in CLINIC.items():
                setattr(clinic, field, value)
            clinic.save()
        for module, function in STEPS:
            if not warranty_pdf and module.endswith("0010_seed_warranty_pdf"):
                continue
            getattr(importlib.import_module(module), function)(django_apps, None)


class Command(BaseCommand):
    help = "Rebuild DREAM DENTAL CLINIC's own setup (doctors, price list, texts, Meta groups) on an empty test copy."

    def handle(self, *args, **options):
        seed_dream()
        self.stdout.write(self.style.SUCCESS("DREAM's setup is in place."))
