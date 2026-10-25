"""Business rules for people. Views call these; nothing here depends on a request."""

import re

import phonenumbers
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.core.models import ClinicSettings

from .models import Lead, PatientProfile, Person

USERNAME_HINT = re.compile(r"[._\d@]|^[a-z]+$")


def normalize_phone(raw, region=None):
    """Return the number in international form (+393451234567), or "" for empty input."""
    raw = (raw or "").strip()
    if not raw:
        return ""
    region = region or ClinicSettings.get().default_phone_region
    try:
        number = phonenumbers.parse(raw, region)
    except phonenumbers.NumberParseException as exc:
        raise ValidationError(_("This doesn't look like a phone number.")) from exc
    if not phonenumbers.is_possible_number(number):
        raise ValidationError(_("This phone number has the wrong number of digits. Check the country code."))
    return phonenumbers.format_number(number, phonenumbers.PhoneNumberFormat.E164)


def format_phone(e164):
    """Readable form for display: +39 345 123 4567."""
    if not e164:
        return ""
    try:
        return phonenumbers.format_number(phonenumbers.parse(e164), phonenumbers.PhoneNumberFormat.INTERNATIONAL)
    except phonenumbers.NumberParseException:
        return e164


def find_duplicates(phone="", email="", exclude_pk=None):
    """People (including archived ones) sharing a phone number or email address (spec §7)."""
    query = Q()
    if phone:
        query |= Q(phone=phone) | Q(phone_alt=phone)
    if email:
        query |= Q(email__iexact=email.strip())
    if not query:
        return Person.objects.none()
    people = Person.all_objects.filter(query).filter(merged_into__isnull=True)
    if exclude_pk:
        people = people.exclude(pk=exclude_pk)
    return people.select_related("patient")


def name_from_handle(handle):
    """Guess first and last name from a social-media name.

    Returns (first, last, looks_like_username). "marco.rossi_92" -> ("Marco", "Rossi", True).
    """
    handle = (handle or "").strip()
    if not handle:
        return "", "", False
    looks_like_username = bool(USERNAME_HINT.search(handle)) or " " not in handle
    parts = [p for p in re.split(r"[\s._\-]+", re.sub(r"[\d@]+", " ", handle)) if p]
    parts = [p.capitalize() if p.islower() or p.isupper() else p for p in parts]
    first = parts[0] if parts else ""
    last = " ".join(parts[1:]) if len(parts) > 1 else ""
    return first, last, looks_like_username


@transaction.atomic
def convert_lead(lead, first_name, last_name):
    """Make the lead's person a patient. The same Person keeps every note, tag and record (spec §7)."""
    person = lead.person
    if hasattr(person, "patient"):
        raise ValidationError(_("This person is already a patient."))
    person.first_name = first_name.strip()
    person.last_name = last_name.strip()
    person.save()
    profile = PatientProfile.objects.create(
        person=person, converted_from_lead=lead, is_sample=person.is_sample,
    )
    lead.converted_at = timezone.now()
    lead.save()
    return profile


@transaction.atomic
def make_patient(person):
    """Patient created directly (not from a lead)."""
    return PatientProfile.objects.create(
        person=person, journey_stage=PatientProfile.Journey.INTERESTED, is_sample=person.is_sample,
    )


def latest_lead(person):
    return Lead.objects.filter(person=person).select_related("source").first()
