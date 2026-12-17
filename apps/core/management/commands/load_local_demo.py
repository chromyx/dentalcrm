"""3.4 Demo site: a small made-up clinic that looks exactly like a real Kartela clinic (docs/DEMO.md).

    python manage.py load_local_demo            # fill an empty copy
    python manage.py load_local_demo --reset    # remove the demo patients and fill again (the nightly job does this)

The copy becomes "Klinika Dentare Demo" on the Pro package (every menu, as a paying clinic sees it), with three made-up
doctors and three logins: pronari (Owner), recepsioni (Admin) and doktori (a doctor). About 20 patients: walk-ins in
lek (some still owing), two Italians in euro (one came from a Meta lead), today's appointments, a visit awaiting its
price, check-ups due, notes on each treatment, an orthodontic chart, a few leads and a sent preventiv. Every patient goes through Klinika's own saving code, so
receipts, payments and reminders are real. Dates count from today, so the demo never looks old.

All patient data is SAMPLE (purge_sample_data removes it). The doctors, logins and clinic name stay. Refused on a live
clinic (only a local copy or one started with DEMO_SITE=true) and on a local copy that holds real patients; on the
demo site the reset also removes the patients visitors typed in. Passwords:
DEMO_PASSWORD for every login when set (the nightly reset puts it back); otherwise a new login gets its own random
password, printed once here and never stored anywhere else.
"""

import importlib
import secrets
from datetime import datetime, time, timedelta
from decimal import Decimal
from io import StringIO

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models.deletion import ProtectedError
from django.utils import timezone

from apps.audit import recorder
from apps.catalogue.models import Service
from apps.clinic.models import Doctor
from apps.clinic.services import new_patient, price_and_pay, record_visit
from apps.core.management.commands.load_pitch_demo import xray
from apps.core.management.commands.purge_sample_data import sample_models
from apps.core.models import ClinicPackage, ClinicSettings, ExchangeRate
from apps.documents.services import store
from apps.finance.models import Payment
from apps.marketing.models import AdSpend, CampaignGroup
from apps.people import services as people
from apps.people.models import Lead, LeadSource, Person
from apps.quotations import services as quotes

CLINIC = "Klinika Dentare Demo"
DOCTORS = ["Dr. Arta Leka", "Dr. Ilir Basha", "Dr. Elona Prifti"]
LOGINS = [("pronari", "Owner"), ("recepsioni", "Admin"), ("doktori", "Staff")]  # doktori = DOCTORS[0]
CAMPAIGN = ("demo-impiante", "Impianti dentali Italia")

# Walk-in patients in lek: (first, last, visit days ago, doctor, [(treatment, tooth)], paid, next appointment, clinical
# note). paid: "all", "half" or "none". next: (days from today, hour, minute, what) or None.
LOCAL = [
    ("Arjola", "Hoxha", 21, 0, [("Root canal treatment", 36, "3 kanale, gjatësia me apex-lokator. Pa dhimbje pas seancës."),
                                ("Filling – grade 3 caries", 36, "Mbushje e përkohshme deri te kurora.")], "all", (0, 9, 30, "Kurorë"),
     "36: devitalizim me 3 kanale, pa dhimbje pas seancës. Mbushja e përkohshme, kurora në vizitën tjetër."),
    ("Blerim", "Shehu", 14, 1, [("Wisdom tooth extraction", 48)], "half", (0, 11, 0, "Heqje e qepjeve"),
     "48: heqje kirurgjikale, 3 qepje. Ibuprofen 400 mg për 3 ditë."),
    ("Elira", "Gjoka", 35, 2, [("Composite bonding veneers", 11), ("Composite bonding veneers", 21)], "all",
     (0, 14, 0, "Kontroll"), "11 dhe 21: faseta kompozit, ngjyra A1. Pacientja e kënaqur."),
    ("Gentian", "Dervishi", 7, 0, [("Filling – grade 2 caries", 26)], "all", (0, 16, 30, "Mbushje 27"),
     "26: karies shkalla 2, mbushje kompozit. Në vizitën tjetër 27."),
    ("Mirela", "Kola", 3, 1, [("Dental cleaning", None)], "all", (1, 10, 0, "Zbardhim"),
     "Pastrim i plotë me ultratinguj. Gingivit i lehtë, këshilla për fill dentar."),
    ("Klodian", "Muça", 42, 2, [("Zirconia crown", 46)], "half", (2, 12, 0, "Vendosje kurore"),
     "46: preparim për kurorë zirkoni, masa dixhitale. Kurorë e përkohshme e vendosur."),
    ("Anisa", "Prifti", 10, 0, [("Simple tooth extraction", 18)], "none", (3, 9, 0, "Kontroll"),
     "18: heqje e thjeshtë pa ndërlikime."),
    ("Erion", "Çela", 28, 1, [("Filling – grade 3 caries", 37, "Karies i thellë afër pulpës, mbrojtje me Ca(OH)2."),
                              ("Filling – grade 2 caries", 47, "Mbushje kompozit, ngjyra A2.")], "all",
     (4, 15, 30, "Kontroll"), "37: karies i thellë afër pulpës, mbrojtje me Ca(OH)2. 47: mbushje e zakonshme."),
    ("Jonida", "Marku", 56, 2, [("Teeth whitening", None)], "all", None, "Zbardhim në klinikë, 3 seanca. Ngjyra nga A3 në A1."),
    ("Dritan", "Duka", 18, 0, [("Root canal treatment", 21)], "all", None, "21: devitalizim pas traume. Radiografi kontrolli e mirë."),
    ("Sara", "Leka", 24, 1, [("Dental cleaning", None), ("Filling – grade 2 caries", 15)], "all", None,
     "Pastrim; 15: karies i vogël, mbushje."),
    ("Ledio", "Basha", 49, 2, [("Metal-ceramic crown", 25)], "half", None, "25: kurorë metal-qeramike e çimentuar."),
    ("Megi", "Hoxha", 5, 0, [("Filling – grade 2 caries", 14)], "all", None, "14: mbushje kompozit."),
    ("Endrit", "Shehu", 63, 1, [("Wisdom tooth extraction", 38)], "all", None, "38: heqje, shërim i mirë."),
    ("Klea", "Gjoka", 12, 2, [("Composite bonding veneers", 12)], "all", None, "12: fasetë kompozit, ngjyra A2."),
    ("Arben", "Kola", 31, 0, [("Simple tooth extraction", 28), ("Dental cleaning", None)], "none", None,
     "28: heqje; pastrim. Paguan pas rrogës."),
]
# A teenager with braces: one orthodontic visit with its chart row (the patient's Orthodontic chart on the Visits tab).
ORTHO = ("Eni", "Leka", 16, 2, {"appliance": "fixed", "upper_wire": "NiTi 0.016", "lower_wire": "NiTi 0.014",
                               "elastics": "Klasa II, 1/4\"", "next_step": "Ndërrim harku pas 6 javësh"})
# Seen today, prices not written yet: Klinika lists it under "Awaiting pricing".
AWAITING = ("Ornela", "Muça", 1, [("Filling – grade 3 caries", 16), ("Root canal treatment", 16)],
            "16: dhimbje nga i ftohti, devitalizim i nisur. Çmimi pas seancës së dytë.")
# Check-ups due today (a visit about six months ago): Klinika lists them under the reminders.
CHECKUP = [("Fatjon", "Dervishi", 0), ("Xhesika", "Çela", 1)]
# Italians who came for treatment in euro: the first through a Meta lead, the second sent by a friend.
INTERNATIONAL = [("Giulia", "Ferri", 20, 1, [("Premium titanium dental implant + abutment", 36)], True),
                 ("Marco", "Bianchi", 9, 0, [("Zirconia crown", 11), ("Zirconia crown", 21)], False)]
# Leads from the Meta campaign that are not patients yet: (first, last, days ago, what happened)
LEADS = [("Luca", "Conti", 0, "new"), ("Chiara", "Greco", 2, "contacted"), ("Paolo", "Gallo", 6, "quote"),
         ("Elena", "Costa", 12, "lost")]


def allowed():
    return getattr(settings, "DEMO_SITE", False) or not (settings.SETTINGS_MODULE or "").endswith(".prod")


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


def at(day, hour, minute=0):
    return timezone.make_aware(datetime.combine(day, time(hour, minute)))


class Command(BaseCommand):
    help = "Fill this copy with a small made-up clinic that looks like a real one (all SAMPLE). Demo and local copies only."

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true", help="Remove the demo patients first, then fill again.")

    def handle(self, *args, reset=False, **options):
        if not allowed():
            raise CommandError("Demo data never goes on a live clinic (set DEMO_SITE=true only on the demo copy).")
        real = Person.all_objects.filter(is_sample=False)
        if real.exists() and not settings.DEMO_SITE:
            raise CommandError("This copy holds real patients: the demo goes only on an empty copy of its own.")
        with recorder.system():
            if reset:
                mark_sample(list(real))  # on the demo site: patients that visitors typed in go too
                call_command("purge_sample_data", "--yes", stdout=StringIO())
            if Person.all_objects.filter(is_sample=True).exists():
                raise CommandError("Sample data is already there: use --reset.")
            if ExchangeRate.current() is None:
                ExchangeRate.objects.create(all_per_eur=Decimal("98.50"), note="Demo rate (load_local_demo)")
            with transaction.atomic():
                doctors = self.clinic()
                count = self.build(doctors)
            lines = self.logins(doctors[0])
        self.stdout.write(self.style.SUCCESS(f"Demo clinic ready: {count} people (patients and leads)."))
        for line in lines:
            self.stdout.write(line)

    def clinic(self):
        """The copy looks like a new paying clinic: its own name, Pro package, made-up doctors, nothing of DREAM's."""
        settings_row = ClinicSettings.get()
        settings_row.name, settings_row.address = CLINIC, "Rruga e Shembullit 1, Tiranë"
        settings_row.phone, settings_row.international_part, settings_row.display_currency = "+355 69 000 0000", True, "ALL"
        settings_row.save()
        if not ClinicPackage.objects.filter(pk=1, config_version__gt=0).exists():
            ClinicPackage(plan="pro", config_version=1, announced_version=1, received_at=timezone.now()).save()
        dream = importlib.import_module("apps.core.migrations.0029_a_new_clinic_starts_empty")  # DREAM's seed rows
        for doctor in Doctor.objects.filter(name__in=dream.DOCTORS):
            try:
                doctor.delete()
            except ProtectedError:
                doctor.active = False
                doctor.save()
        for group in CampaignGroup.objects.filter(name__in=dream.GROUPS):
            group.delete()
        doctors = []
        for order, name in enumerate(DOCTORS):
            doctor, _created = Doctor.objects.get_or_create(name=name, defaults={"order": order})
            doctor.active = True
            doctor.save()
            doctors.append(doctor)
        return doctors

    def rows(self, treatments, doctor):
        """Klinika's rows: (treatment, tooth) or (treatment, tooth, the doctor's note on it)."""
        names = {name for name, *_rest in treatments}
        services = {s.name_en: s for s in Service.objects.filter(active=True, name_en__in=names)}
        missing = names - set(services)
        if missing:
            raise CommandError(f"The price list has no {', '.join(sorted(missing))}.")
        return [{"service": services[name], "name": services[name].name_sq or name, "teeth": [tooth] if tooth else [],
                 "quantity": None, "unit_price": None, "doctor": doctor, "note": note[0] if note else ""}
                for name, tooth, *note in treatments]

    def build(self, doctors):
        today = timezone.localdate()
        made = []
        for i, (first, last, ago, doc, treatments, paid, following, note) in enumerate(LOCAL):
            day, doctor = today - timedelta(days=ago), doctors[doc]
            person = new_patient(first_name=first, last_name=last, phone=f"+35569{2000000 + i * 7919:07d}",
                                 allergies="Penicilinë" if i in (1, 9) else "", consent_whatsapp=True)
            visit = record_visit(person, rows=self.rows(treatments, doctor), doctor=doctor, date=day, currency="ALL",
                                 note=note, fill_prices=True, remind_months=6 if i % 5 == 0 else None,
                                 next_at=at(today + timedelta(days=following[0]), *following[1:3]) if following else None,
                                 next_what=following[3] if following else "")
            self.pay(visit, paid, day, method=Payment.Method.CARD if i % 4 == 3 else Payment.Method.CASH,
                     pay_by=day + timedelta(days=14) if paid != "all" else None)
            made.append(person)
        first, last, ago, doc, ortho = ORTHO
        person = new_patient(first_name=first, last_name=last, phone="+355692999002", consent_whatsapp=True)
        visit = record_visit(person, rows=self.rows([("Dental cleaning", None, "Pastrim rreth breketave.")], doctors[doc]),
                             doctor=doctors[doc], date=today - timedelta(days=ago), currency="ALL", fill_prices=True,
                             note="Kontroll ortodontik, higjiena e mirë.", ortho=ortho,
                             next_at=at(today + timedelta(days=26), 17), next_what="Kontroll ortodontik")
        self.pay(visit, "all", visit.date)
        made.append(person)
        first, last, doc, treatments, note = AWAITING
        person = new_patient(first_name=first, last_name=last, phone="+355692999001")
        record_visit(person, rows=self.rows(treatments, doctors[doc]), doctor=doctors[doc], date=today, currency="ALL",
                     note=note)
        made.append(person)
        for k, (first, last, doc) in enumerate(CHECKUP):
            day = today - timedelta(days=183 + k)
            person = new_patient(first_name=first, last_name=last, phone=f"+35568{3000000 + k * 104729:07d}")
            visit = record_visit(person, rows=self.rows([("Dental cleaning", None)], doctors[doc]), doctor=doctors[doc],
                                 date=day, currency="ALL", note="Pastrim. Kontroll pas 6 muajsh.", fill_prices=True)
            self.pay(visit, "all", day)
            people.add_follow_up(person, today - timedelta(days=k), rule_key=f"klinika:{visit.pk}",
                                 reason="Kontroll pas 6 muajsh")
            made.append(person)
        sources = {s.name: s for s in LeadSource.objects.all()}
        for k, (first, last, ago, doc, treatments, from_meta) in enumerate(INTERNATIONAL):
            day = today - timedelta(days=ago)
            person = Person.objects.create(first_name=first, last_name=last, phone=f"+39345111{k:04d}",
                                           nationality="Italian", international=True, preferred_language="it")
            if from_meta:
                lead = Lead.objects.create(person=person, received_at=at(day - timedelta(days=30), 10),
                                           source=sources.get("Facebook ad"), campaign_id=CAMPAIGN[0],
                                           campaign_name=CAMPAIGN[1], platform="fb")
                people.log_contact(person, "whatsapp", "interested", at=lead.received_at + timedelta(hours=2),
                                   summary="Vuole un preventivo per un impianto.")
                people.convert_lead(lead, first, last)
            visit = record_visit(person, rows=self.rows(treatments, doctors[doc]), doctor=doctors[doc], date=day,
                                 currency="EUR", fill_prices=True,
                                 note="36: impianto, guarigione regolare. Controllo tra 3 mesi." if from_meta else
                                 "11 e 21: corone in zirconio, colore A2.")
            self.pay(visit, "all", day, method=Payment.Method.CARD)
            if from_meta:
                store(person, xray("demo_opt.jpg"), "xray", visit=visit, date=day)
            made.append(person)
        made += self.leads(today, sources)
        mark_sample(made)
        for day in range(30, -1, -1):  # what the campaign cost, for Campaigns
            spent = today - timedelta(days=day)
            AdSpend.objects.create(date=spent, campaign_id=CAMPAIGN[0], campaign_name=CAMPAIGN[1], spend=Decimal("10"),
                                   impressions=2100, clicks=60, platform_leads=1 if day % 6 == 0 else 0, is_sample=True)
        return len(made)

    def pay(self, visit, paid, day, method=Payment.Method.CASH, pay_by=None):
        """Calculate the total with the price list's prices (receipt made); the patient pays all, half or nothing."""
        visit.refresh_from_db()
        amount = {"all": visit.subtotal, "half": (visit.subtotal / 2).quantize(Decimal("1")), "none": None}[paid]
        price_and_pay(visit, paid=amount, method=method, pay_by=pay_by, date=day)

    def leads(self, today, sources):
        made = []
        for k, (first, last, ago, what) in enumerate(LEADS):
            person = Person.objects.create(first_name=first, last_name=last, phone=f"+39345222{k:04d}",
                                           nationality="Italian", international=True, preferred_language="it")
            lead = Lead.objects.create(person=person, received_at=at(today - timedelta(days=ago), 9 + k),
                                       source=sources.get("Instagram ad" if k % 2 else "Facebook ad"),
                                       campaign_id=CAMPAIGN[0], campaign_name=CAMPAIGN[1], platform="ig" if k % 2 else "fb")
            made.append(person)
            if what == "new":
                continue
            people.log_contact(person, "whatsapp", "interested", at=lead.received_at + timedelta(hours=1),
                               summary="Chiede i prezzi degli impianti.", next_follow_up=today + timedelta(days=1),
                               follow_up_reason="Richiamare dopo la panoramica")
            if what == "lost":
                people.log_contact(person, "call", "not_interested", at=lead.received_at + timedelta(days=2),
                                   summary="Ha scelto una clinica in Italia.", stage="lost", lost_reason="Clinica in Italia")
            elif what == "quote":
                version = quotes.create_quotation(person)
                implant = Service.objects.get(active=True, name_en="Premium titanium dental implant + abutment")
                quotes.add_service_line(version, implant, teeth=[36, 46])
                quotes.mark_sent(version)
        return made

    def logins(self, doctor):
        """pronari (Owner), recepsioni (Admin), doktori (the first doctor). Returns the lines to print."""
        password = getattr(settings, "DEMO_PASSWORD", "")
        lines = []
        for username, role in LOGINS:
            user, created = get_user_model().objects.get_or_create(username=username)
            user.is_superuser, user.is_staff, user.is_active = role == "Owner", role != "Staff", True
            if password:
                user.set_password(password)
                shown = "DEMO_PASSWORD"
            elif created:
                shown = secrets.token_urlsafe(9)
                user.set_password(shown)
            else:
                shown = "unchanged"
            user.save()
            lines.append(f"  {role:<6} {username:<11} password: {shown}")
        doctor.user = get_user_model().objects.get(username="doktori")
        code = None if doctor.code else f"{secrets.randbelow(9000) + 1000}"
        if code:
            doctor.set_code(code)
        doctor.save()
        lines.append(f"  {doctor.name}'s code for Finances → My money: {code or 'unchanged'}")
        call_command("axes_reset", stdout=StringIO())  # a prospect who typed a wrong password 5 times can try again
        return lines
