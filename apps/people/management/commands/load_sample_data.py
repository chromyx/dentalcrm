"""Add clearly labelled demo leads and patients for trying the CRM. Remove them with purge_sample_data."""

from datetime import date, timedelta

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from apps.core.models import Tag
from apps.people.models import Lead, LeadSource, Note, PatientProfile, Person

LEADS = [
    # (social handle or name, phone, source, campaign)
    ("marco.rossi_92", "+393451230001", "Facebook ad", "Implants Italy - Oct"),
    ("giulia_b", "+393451230002", "Instagram ad", "Zirconia crowns promo"),
    ("Luca Bianchi", "+393451230003", "WhatsApp", ""),
    ("anna.verdi", "", "Facebook ad", "Implants Italy - Oct"),
]
PATIENTS = [
    # (first, last, phone, email, birth, tags)
    ("Sample", "Patient One", "+393451239901", "sample1@example.com", date(1968, 4, 12), ["Implants"]),
    ("Sample", "Patient Two", "+355691239902", "", date(1975, 9, 3), ["Zirconia", "VIP"]),
    ("Sample", "Patient Three", "+393451239903", "sample3@example.com", None, []),
]


class Command(BaseCommand):
    help = "Create demo leads and patients marked as SAMPLE. Safe to run twice."

    @transaction.atomic
    def handle(self, *args, **options):
        if Person.all_objects.filter(is_sample=True).exists():
            self.stdout.write("Sample data already present; nothing added.")
            return
        now = timezone.now()
        for i, (name, phone, source, campaign) in enumerate(LEADS):
            looks_like_handle = " " not in name
            person = Person.objects.create(
                first_name="" if looks_like_handle else name.split()[0],
                last_name="" if looks_like_handle else name.split()[1],
                social_handle=name if looks_like_handle else "", phone=phone, is_sample=True,
            )
            Lead.objects.create(
                person=person, source=LeadSource.objects.filter(name=source).first(), campaign_name=campaign,
                received_at=now - timedelta(days=i * 2), is_sample=True,
            )
        for first, last, phone, email, birth, tags in PATIENTS:
            person = Person.objects.create(
                first_name=first, last_name=last, phone=phone, email=email, date_of_birth=birth, is_sample=True,
            )
            PatientProfile.objects.create(person=person, journey_stage=PatientProfile.Journey.INTERESTED, is_sample=True)
            for tag in tags:
                person.tags.add(Tag.get_or_create_by_name(tag))
            Note.objects.create(person=person, text="Sample note: prefers appointments in the morning.", is_sample=True)
            Note.objects.create(person=person, text="Sample pinned note: allergic to penicillin.", pinned=True, is_sample=True)
        add_sample_activity()
        self.stdout.write(self.style.SUCCESS(f"Added {len(LEADS)} sample leads and {len(PATIENTS)} sample patients."))


def add_sample_activity():
    """Contacts, follow-ups and stage moves on the sample leads, so Today and the lead board show something."""
    from apps.people import services

    today = timezone.localdate()
    leads = {lead.person.display_name: lead for lead in Lead.objects.filter(is_sample=True).select_related("person")}
    if (lead := leads.get("giulia_b")) and not lead.person.contacts.exists():
        services.log_contact(lead.person, "whatsapp", "interested", summary="Sample: wants zirconia crowns, asked for prices.",
                             at=timezone.now() - timedelta(days=5))
        services.change_stage(lead, Lead.Stage.INTERESTED)
        services.add_follow_up(lead.person, today - timedelta(days=1), "Sample: send preventiv")
    if (lead := leads.get("Luca Bianchi")) and not lead.person.contacts.exists():
        services.log_contact(lead.person, "call", "reached", summary="Sample: called, will discuss with family.",
                             at=timezone.now() - timedelta(hours=3))
        services.add_follow_up(lead.person, today, "Sample: call back after family decision")
    if (lead := leads.get("anna.verdi")) and not lead.person.contacts.exists():
        services.log_contact(lead.person, "social", "no_answer", at=timezone.now() - timedelta(days=8))
