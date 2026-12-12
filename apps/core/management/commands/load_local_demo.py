"""3.4 Demo site: a made-up local clinic (Albanian walk-in patients) for showing Kartela to other clinics.

    python manage.py load_local_demo            # fill an empty copy
    python manage.py load_local_demo --reset    # remove the demo patients and fill again (the nightly job does this)

Every patient goes through Klinika's own saving code (clinic.services.register), so receipts, payments, the next
appointments and check-up reminders are real. Dates count back from today, so the demo always looks current.
Everything is SAMPLE (purge_sample_data removes it). Refused on a live clinic: only on a local copy or a copy
started with DEMO_SITE=true. With DEMO_PASSWORD set, it also (re)makes the login "demo" (Admin) with that password.
"""

import random
from io import StringIO
from datetime import datetime, time, timedelta
from decimal import Decimal

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from apps.audit import recorder
from apps.catalogue.models import Service
from apps.clinic.models import Doctor, Receipt
from apps.clinic.services import register
from apps.core.management.commands.purge_sample_data import sample_models
from apps.core.models import ExchangeRate
from apps.people.models import Person

FIRST = ["Arta", "Blerim", "Elira", "Gentian", "Mirela", "Klodian", "Anisa", "Erion", "Jonida", "Dritan", "Sara",
         "Ledio", "Megi", "Endrit", "Klea", "Arben", "Ornela", "Fatjon", "Xhesika", "Ilir", "Besa", "Altin", "Eni", "Sokol"]
LAST = ["Hoxha", "Shehu", "Leka", "Dervishi", "Gjoka", "Kola", "Basha", "Muça", "Prifti", "Çela", "Marku", "Duka"]
PATIENTS = 24


def allowed():
    return getattr(settings, "DEMO_SITE", False) or not (settings.SETTINGS_MODULE or "").endswith(".prod")


def remove_demo():
    """Receipts point at their visit (PROTECT): those of demo visits go first, then everything SAMPLE."""
    for receipt in Receipt.objects.filter(visit__is_sample=True):
        receipt.delete()
    call_command("purge_sample_data", "--yes", stdout=StringIO())


def mark_sample(people):
    """Everything made for these people becomes SAMPLE, so the reset removes it all."""
    for model in sample_models():
        names = {f.name for f in model._meta.concrete_fields}
        if model is Person:
            rows = model._base_manager.filter(pk__in=[p.pk for p in people])
        elif "person" in names:
            rows = model._base_manager.filter(person__in=people)
        else:
            continue
        for row in rows.filter(is_sample=False):
            row.is_sample = True
            row.save(update_fields=["is_sample"])


class Command(BaseCommand):
    help = "Fill this copy with a made-up local clinic (all SAMPLE). Demo and local copies only."

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true", help="Remove the demo patients first, then fill again.")

    def handle(self, *args, reset=False, **options):
        if not allowed():
            raise CommandError("Demo data never goes on a live clinic (set DEMO_SITE=true only on the demo copy).")
        with recorder.system():
            if reset:
                remove_demo()
            if Person.all_objects.filter(is_sample=True).exists():
                raise CommandError("Sample data is already there: use --reset.")
            if ExchangeRate.current() is None:
                ExchangeRate.objects.create(all_per_eur=Decimal("98.50"), note="Demo rate (load_local_demo)")
            with transaction.atomic():
                count = self.build()
            self.demo_login()
        self.stdout.write(self.style.SUCCESS(f"Demo clinic ready: {count} patients."))

    def build(self):
        rng = random.Random(7)  # the same demo every night
        today = timezone.localdate()
        doctors = list(Doctor.objects.filter(active=True)) or [Doctor.objects.create(name="Dr. Demo")]
        rate = ExchangeRate.current().all_per_eur
        services = [s for s in Service.objects.filter(active=True, price__gt=0)[:40] if s.lek_price(rate)]
        if not services:
            raise CommandError("The price list is empty.")
        people = []
        for i in range(PATIENTS):
            day = today - timedelta(days=rng.randint(0, 60))
            picked = rng.sample(services, k=rng.choice([1, 1, 2, 3]))
            rows = [{"service": s, "name": s.name_sq or s.name_en, "teeth": [rng.choice([11, 16, 21, 26, 36, 46])],
                     "quantity": None, "unit_price": s.lek_price(rate)} for s in picked]
            total = sum(s.lek_price(rate) for s in picked)
            paid = total if i % 3 else (total / 2).quantize(Decimal("1"))
            soon = timezone.make_aware(datetime.combine(today + timedelta(days=rng.randint(1, 20)), time(rng.choice([9, 11, 14, 16]))))
            receipt = register(
                rows=rows, doctor=doctors[i % len(doctors)], date=day, currency="ALL", paid=paid, method="cash",
                first_name=FIRST[i % len(FIRST)], last_name=LAST[(i * 5) % len(LAST)],
                phone=f"+35569{1000000 + i * 7919:07d}", allergies="Penicilinë" if i % 8 == 0 else "",
                next_at=soon if i % 4 == 0 else None, next_what="Kontroll" if i % 4 == 0 else "",
                remind_months=6 if i % 5 == 0 else None, pay_by=day + timedelta(days=30) if paid < total else None)
            people.append(receipt.visit.person)
        mark_sample(people)
        return len(people)

    def demo_login(self):
        password = getattr(settings, "DEMO_PASSWORD", "")
        if not password:
            return
        user, _created = get_user_model().objects.get_or_create(username="demo", defaults={"is_staff": True})
        user.is_staff, user.is_superuser, user.is_active = True, False, True
        user.set_password(password)
        user.save()
