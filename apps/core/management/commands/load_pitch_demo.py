"""A full made-up clinic for the sales pitch recording (docs/PLAN_SALES_PITCH.md).

About 45 leads over the last 3 months from two ad campaigns with their daily spend, and what became of them: calls,
preventivi (with PDFs), visits and appointments, flights and hotels, payments in EUR and lek, drawn photos. Marco
Rossi arrives as a new lead today: the recording follows him. Dates are counted back from today, so the demo always
looks current. Everything is SAMPLE (purge_sample_data removes it). Local copies only, never the live CRM.
"""

from datetime import datetime, time, timedelta
from decimal import Decimal
from io import BytesIO

from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone
from PIL import Image, ImageDraw, ImageFont

from apps.audit import recorder
from apps.catalogue.models import Service
from apps.core.models import ClinicSettings, ExchangeRate
from apps.documents import services as documents
from apps.finance.models import Expense, Payment
from apps.marketing.models import AdSpend
from apps.people import services as people
from apps.people.models import Lead, LeadSource, Note, Person
from apps.quotations import services as quotes
from apps.visits import services as visits
from apps.visits.models import Appointment

# (Meta campaign id, name, € a day, treatment it sells)
CAMPAIGNS = [("demo-implants", "Impianti dentali Italia", Decimal("14"), "implants"),
             ("demo-zirconia", "Corone in zirconia", Decimal("9"), "crowns")]
FIRST = ["Giulia", "Luca", "Francesca", "Alessandro", "Chiara", "Matteo", "Sara", "Davide", "Elena", "Paolo",
         "Valentina", "Roberto", "Federica", "Stefano", "Laura", "Andrea", "Silvia", "Giorgio", "Marta", "Fabio"]
LAST = ["Bianchi", "Colombo", "Ricci", "Marino", "Greco", "Bruno", "Gallo", "Conti", "De Luca", "Costa",
        "Mancini", "Lombardi", "Moretti", "Barbieri", "Fontana", "Santoro", "Mariani", "Rinaldi", "Caruso", "Ferri"]
CITIES = ["Milano", "Bergamo", "Bologna", "Torino", "Verona", "Bari", "Roma", "Firenze", "Brescia", "Padova"]
TEETH = [36, 46, 15, 25, 26, 16, 14, 24, 11, 21, 12, 22]
MARCO = {"Quale trattamento ti interessa?": "Impianti dentali", "Quando vorresti venire in Albania?": "Entro 2 mesi",
         "Città": "Milano"}


def outcome(days_ago, i):
    """Where a made-up lead got to: older leads had time to go further. About 1 preventivo in 3 is accepted, as
    doctors would expect; a lower rate looks fake to them too."""
    if days_ago > 60:
        return ("completed", "lost", "quote_sent", "no_answer", "lost", "visit1_done", "quote_sent")[i % 7]
    if days_ago > 30:
        return ("accepted", "lost", "quote_sent", "no_answer", "lost", "lost", "quote_sent")[i % 7]
    if days_ago > 7:
        return ("quote_sent", "contacted", "lost", "no_answer", "quote_sent", "lost")[i % 6]
    return ("new", "contacted", "quote_sent", "no_answer")[i % 4]


def at(day, hour=10):
    return timezone.make_aware(datetime.combine(day, time(hour)))


def smile(label, shade, name):
    """A drawn tooth marked SAMPLE: never a real patient's photo."""
    img = Image.new("RGB", (1200, 900), "#EEF0F3")
    draw = ImageDraw.Draw(img)
    for root in ([(480, 450), (575, 450), (550, 730), (505, 730)], [(625, 450), (720, 450), (695, 730), (650, 730)]):
        draw.polygon(root, fill=shade, outline="#B8BEC8", width=5)
    draw.rounded_rectangle((440, 190, 760, 520), radius=130, fill=shade, outline="#B8BEC8", width=6)
    draw.text((40, 820), f"SAMPLE - {label} photo", fill="#6B7280", font=ImageFont.load_default(size=40))
    buf = BytesIO()
    img.save(buf, "JPEG", quality=88)
    return SimpleUploadedFile(name, buf.getvalue(), content_type="image/jpeg")


def xray(name):
    img = Image.new("L", (1400, 700), 25)
    draw = ImageDraw.Draw(img)
    for k in range(14):
        draw.rounded_rectangle((120 + k * 85, 220, 180 + k * 85, 480), radius=20, fill=170)
    draw.text((40, 40), "SAMPLE - panoramic X-ray", fill=230, font=ImageFont.load_default(size=48))
    buf = BytesIO()
    img.save(buf, "JPEG", quality=90)
    return SimpleUploadedFile(name, buf.getvalue(), content_type="image/jpeg")


class Command(BaseCommand):
    help = "Create the made-up demo clinic for the pitch recording (all SAMPLE). Local copies only."

    def handle(self, *args, **options):
        if settings.SETTINGS_MODULE.endswith(".prod"):
            raise CommandError("Demo data never goes on the live CRM.")
        if Person.all_objects.filter(is_sample=True).exists():
            raise CommandError("Sample data is already there: run purge_sample_data --yes first.")
        if ExchangeRate.current() is None:
            ExchangeRate.objects.create(all_per_eur=Decimal("98.50"), note="Demo rate (load_pitch_demo)")
        with recorder.system(), transaction.atomic():
            clinic = ClinicSettings.get()
            if not clinic.name:  # an empty copy becomes the Kartela demo clinic: a dental-tourism clinic with Italian leads
                clinic.name, clinic.international_part = "Kartela Demo Clinic", True
                clinic.default_currency, clinic.default_phone_region = "EUR", "IT"
                clinic.save()
            count = self.build()
        self.stdout.write(self.style.SUCCESS(f"Demo clinic ready: {count} leads, Marco Rossi is today's new lead."))

    def build(self):
        today = timezone.localdate()
        sources = {s.name: s for s in LeadSource.objects.all()}
        leads_per_day = {}
        days = list(range(88, 0, -2))
        for i, days_ago in enumerate(days):
            campaign_id, campaign_name, _spend, kind = CAMPAIGNS[1 if i % 3 == 2 else 0]  # two in three come for implants
            platform = "ig" if i % 4 == 1 else "fb"
            person = Person.objects.create(
                first_name=FIRST[i % 20], last_name=LAST[(i * 7 + i // 20) % 20], phone=f"+39345000{i:04d}",
                nationality="Italian", address=CITIES[i % 10], is_sample=True)
            lead = Lead.objects.create(
                person=person, received_at=at(today - timedelta(days=days_ago), 9 + i % 10),
                source=sources.get("Instagram ad" if platform == "ig" else "Facebook ad"),
                campaign_id=campaign_id, campaign_name=campaign_name, platform=platform, is_sample=True)
            key = (campaign_id, timezone.localtime(lead.received_at).date())
            leads_per_day[key] = leads_per_day.get(key, 0) + 1
            self.story(lead, outcome(days_ago, i), kind, i, today)

        marco = Person.objects.create(first_name="Marco", last_name="Rossi", social_handle="marco.rossi_75",
                                      phone="+393450009999", email="marco.rossi@example.com", nationality="Italian",
                                      is_sample=True)
        Lead.objects.create(person=marco, received_at=timezone.now() - timedelta(minutes=25), source=sources.get("Facebook ad"),
                            campaign_id=CAMPAIGNS[0][0], campaign_name=CAMPAIGNS[0][1], platform="fb",
                            form_answers=MARCO, is_sample=True)

        for days_ago in range(90, -1, -1):
            day = today - timedelta(days=days_ago)
            for campaign_id, name, spend, _kind in CAMPAIGNS:
                AdSpend.objects.create(date=day, campaign_id=campaign_id, campaign_name=name, spend=spend,
                                       impressions=int(spend * 210), clicks=int(spend * 6),
                                       platform_leads=leads_per_day.get((campaign_id, day), 0), is_sample=True)
        quotes.expire_overdue()  # preventivi sent long ago and never answered
        return len(days) + 1

    def story(self, lead, kind, treatment, i, today):
        person, received = lead.person, lead.received_at
        if kind == "new":
            return
        if kind == "no_answer":
            people.log_contact(person, "call", "no_answer", at=received + timedelta(hours=1))
            people.add_follow_up(person, today - timedelta(days=i % 3), "Call again: no answer yesterday")
            return
        people.log_contact(person, "whatsapp", "interested", at=received + timedelta(hours=2),
                           summary="Wants prices and how the two visits work.")
        if kind == "contacted":
            people.add_follow_up(person, today + timedelta(days=i % 2), "Send the preventivo after the panoramic X-ray")
            return
        if kind == "lost":
            people.log_contact(person, "call", "not_interested", at=received + timedelta(days=3),
                               summary="Decided to stay with a clinic in Italy.", stage="lost",
                               lost_reason="Chose a clinic at home")
            return
        if i % 6 == 0:
            Note.objects.create(person=person, text="Allergic to penicillin.", pinned=True, is_sample=True)
        version = self.preventivo(person, treatment, i)
        quotes.mark_sent(version)
        sent = min(received + timedelta(days=2), timezone.now())
        version.sent_at = version.locked_at = sent
        version.valid_until = timezone.localtime(sent).date() + timedelta(days=version.valid_days)
        version.save()
        if kind == "quote_sent":
            return
        quotes.accept(version, accepted_on=timezone.localtime(sent).date() + timedelta(days=3))
        people.convert_lead(lead, person.first_name, person.last_name)
        visit1, visit2 = visits.plan_from_quotation(version)
        if kind == "accepted":  # coming in the next two weeks: fills the calendar and Today
            self.visit(visit1, today + timedelta(days=1 + i % 13), done=False, i=i)
            people.change_stage(lead, "booked")
        else:
            first = timezone.localtime(received).date() + timedelta(days=14)
            self.visit(visit1, first, done=True, i=i)
            self.pay(visit1, "EUR", Payment.Method.CARD)
            documents.store(person, smile("Before", "#D8C27A", f"before_{i}.jpg"), "before", visit=visit1, date=first)
            documents.store(person, xray(f"opt_{i}.jpg"), "xray", visit=visit1, date=first)
            people.change_stage(lead, "treatment")
            if kind == "completed":
                second = first + timedelta(days=35)
                self.visit(visit2, second, done=True, i=i)
                self.pay(visit2, "ALL", Payment.Method.CASH)
                documents.store(person, smile("After", "#FBFBF7", f"after_{i}.jpg"), "after", visit=visit2, date=second)
                people.change_stage(lead, "completed")
            else:  # the crowns are fitted in the coming weeks
                self.visit(visit2, today + timedelta(days=i % 12), done=False, i=i)  # one of them today
        people.refresh_journey(person)

    def preventivo(self, person, treatment, i):
        version = quotes.create_quotation(person)
        count = 2 + i % 5 if treatment == "implants" else 4 + i % 8
        teeth = TEETH[:count]
        if treatment == "implants":
            self.line(version, "Implant study + 3D scan + treatment planning", Decimal("0"), visit_no=1)
            self.line(version, "Premium titanium dental implant + abutment", Decimal("300"), teeth, visit_no=1)
        self.line(version, "Zirconia crown", Decimal("150"), teeth, visit_no=2)
        return version

    def line(self, version, name_en, price, teeth=None, visit_no=None):
        service = Service.objects.filter(name_en=name_en, active=True).first()
        if service:
            return quotes.add_service_line(version, service, teeth=teeth, visit_no=visit_no)
        return quotes.add_custom_line(version, name_en, price, quantity=len(teeth or [1]), visit_no=visit_no)

    def visit(self, visit, day, done, i):
        person = visit.person
        flight = Expense.objects.create(
            person=person, visit=visit, category="flight", direction="arrival", description="Ryanair BGY → TIA",
            route="BGY → TIA", reference=f"FR{4210 + i * 2 + visit.number}", starts_at=at(day, 7), ends_at=at(day, 9),
            amount=Decimal("89"), paid_by="patient", date=day, is_sample=True)
        visits.travel_saved(flight)
        Expense.objects.create(person=person, visit=visit, category="hotel", description="Hotel, 3 nights",
                               route="Hotel Tirana Centre", amount=Decimal("165"), date=day,
                               status="paid" if done else "planned", is_sample=True)
        what = "Implants" if visit.number == 1 else "Crowns fitting"
        for k, hour in enumerate((10, 15) if visit.number == 1 else (11,)):
            appointment = Appointment.objects.create(visit=visit, starts_at=at(day + timedelta(days=k * 2), hour),
                                                     duration_minutes=90, what=what if k == 0 else "Check",
                                                     status="done" if done else "planned")
            visits.appointment_saved(appointment)
        if done:
            visits.mark_done(visit)

    def pay(self, visit, currency, method):
        euros = visit.amount
        amount = euros if currency == "EUR" else (euros * ExchangeRate.current().all_per_eur).quantize(Decimal("1"))
        Payment.objects.create(person=visit.person, visit=visit, amount=amount, currency=currency, method=method,
                               date=visit.date, kind="payment", is_sample=True)
