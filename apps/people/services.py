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


@transaction.atomic
def remove_as_patient(person):
    """Made a patient by mistake: back to the leads. Only the patient badge and journey go; notes, preventivi,
    visits and payments all stay on the same person. The lead they came from is open again (or a new one is made)."""
    profile = PatientProfile.all_objects.filter(person=person).first()
    if profile is None:
        raise ValidationError(_("This person is not a patient."))
    lead = profile.converted_from_lead or Lead.all_objects.filter(person=person).order_by("-received_at").first()
    profile.hard_delete()
    if lead:
        lead.converted_at = None
        lead.archived_at = None
        lead.save()
    else:
        lead = Lead.objects.create(person=person, stage=Lead.Stage.CONTACTED if person.last_contacted_at else Lead.Stage.NEW)
    return lead


def person_activity(person, limit=10):
    """Everything recorded about this person and their linked records, newest first.

    Later steps add their own record types here (preventivs, visits, payments...)."""
    from django.contrib.contenttypes.models import ContentType

    from apps.audit.models import AuditLog

    from .models import ContactEvent, FollowUp, LeadStageChange, Note

    def ids(qs):
        return [str(pk) for pk in qs.values_list("pk", flat=True)]

    related = {
        Person: [str(person.pk)],
        Lead: ids(Lead.all_objects.filter(person=person)),
        PatientProfile: ids(PatientProfile.all_objects.filter(person=person)),
        Note: ids(Note.all_objects.filter(person=person)),
        ContactEvent: ids(ContactEvent.all_objects.filter(person=person)),
        FollowUp: ids(FollowUp.all_objects.filter(person=person)),
        LeadStageChange: ids(LeadStageChange.objects.filter(lead__person=person)),
    }
    query = Q()
    for model, pks in related.items():
        if pks:
            query |= Q(content_type=ContentType.objects.get_for_model(model), object_id__in=pks)
    return AuditLog.objects.filter(query).exclude(action__in=["login", "logout"]).select_related("content_type")[:limit]


def latest_lead(person):
    return Lead.objects.filter(person=person).select_related("source").first()


# ---------- Contact tracking (step A7b) ----------

@transaction.atomic
def change_stage(lead, stage, note="", lost_reason=""):
    """Move a lead to another stage and record the move. Lost needs a reason (spec §7)."""
    from .models import LeadStageChange

    if stage not in Lead.Stage.values:
        raise ValidationError(_("Unknown stage."))
    if stage == Lead.Stage.LOST and not (lost_reason or lead.lost_reason).strip():
        raise ValidationError(_("Say why the lead was lost."))
    if stage == lead.stage:
        return lead
    LeadStageChange.objects.create(lead=lead, from_stage=lead.stage, to_stage=stage, note=note[:250])
    lead.stage = stage
    if stage == Lead.Stage.LOST:
        lead.lost_reason = (lost_reason or lead.lost_reason).strip()[:200]
    lead.save()
    return lead


def refresh_last_contacted(person):
    """Last-contacted date = the most recent contact on the file, so corrections are always reflected."""
    from .models import ContactEvent

    latest = ContactEvent.objects.filter(person=person).order_by("-at").values_list("at", flat=True).first()
    if person.last_contacted_at != latest:
        person.last_contacted_at = latest
        person.save()


@transaction.atomic
def log_contact(person, channel, outcome, summary="", at=None, next_follow_up=None, follow_up_reason="",
                close_follow_up=None, stage=None, lost_reason=""):
    """Record a contact; close the follow-ups it answers, plan the next one if one is chosen, and move the lead.

    Logging a contact closes the person's open follow-ups (clinic, 2026-10-30: "contacted" means done), whatever
    their date; calls and video calls booked at a time keep theirs. No new follow-up is planned by itself: the clinic
    plans its own, and anyone left without one shows on Today under "No answer, nothing planned" after a day."""
    from .models import ContactEvent, FollowUp

    event = ContactEvent.objects.create(
        person=person, channel=channel, outcome=outcome, summary=summary.strip(),
        at=at or timezone.now(), is_sample=person.is_sample,
    )
    refresh_last_contacted(person)
    if close_follow_up is not None:
        complete_follow_up(close_follow_up, result=event.get_outcome_display())
    for answered in FollowUp.objects.filter(person=person, status=FollowUp.Status.OPEN, kind="follow_up"):
        complete_follow_up(answered, result=event.get_outcome_display())
    lead = open_lead(person)
    if lead and stage:
        change_stage(lead, stage, note=summary, lost_reason=lost_reason)
    elif lead and lead.stage == Lead.Stage.NEW and outcome != "no_answer":
        change_stage(lead, Lead.Stage.CONTACTED)  # first real contact moves a new lead on by itself
    if next_follow_up:
        add_follow_up(person, next_follow_up, follow_up_reason or _("Follow up"))
    return event


def add_follow_up(person, due_on, reason="", rule_key="", kind="follow_up", time=None):
    """Create a follow-up. With a rule_key it is created at most once, however often the rule runs."""
    from .models import FollowUp

    if rule_key:
        follow_up, _created = FollowUp.objects.get_or_create(
            rule_key=rule_key, defaults={"person": person, "due_on": due_on, "reason": reason, "is_sample": person.is_sample},
        )
        return follow_up
    return FollowUp.objects.create(person=person, due_on=due_on, reason=reason, kind=kind, time=time, is_sample=person.is_sample)


def complete_follow_up(follow_up, result=""):
    from .models import FollowUp

    if follow_up.status != FollowUp.Status.OPEN:
        return follow_up
    follow_up.status = FollowUp.Status.DONE
    follow_up.done_at = timezone.now()
    follow_up.result = result[:250]
    follow_up.save()
    return follow_up


def open_lead(person):
    """The lead currently being worked on (newest that is not lost or archived)."""
    return Lead.objects.filter(person=person).exclude(stage=Lead.Stage.LOST).order_by("-received_at").first()


def timeline(person, limit=100):
    """One chronological feed for the patient file: contacts, notes, follow-ups, stage moves, lead arrivals."""
    from .models import ContactEvent, FollowUp, LeadStageChange, Note

    items = []
    for c in ContactEvent.objects.filter(person=person):
        items.append({"at": c.at, "kind": "contact", "obj": c})
    for n in Note.objects.filter(person=person):
        items.append({"at": n.created_at, "kind": "note", "obj": n})
    for f in FollowUp.objects.filter(person=person).exclude(status=FollowUp.Status.OPEN):  # open ones show under "Coming up"
        items.append({"at": f.done_at or f.created_at, "kind": "follow_up", "obj": f})
    for s in LeadStageChange.objects.filter(lead__person=person):
        items.append({"at": s.at, "kind": "stage", "obj": s})
    for lead in Lead.all_objects.filter(person=person):
        items.append({"at": lead.received_at, "kind": "lead", "obj": lead})
        if lead.converted_at:
            items.append({"at": lead.converted_at, "kind": "converted", "obj": lead})
    from apps.quotations.models import QuotationVersion

    for v in QuotationVersion.objects.filter(quotation__person=person).select_related("quotation"):
        items.append({"at": v.created_at, "kind": "quote_created", "obj": v})
        if v.sent_at:
            items.append({"at": v.sent_at, "kind": "quote_sent", "obj": v})
        if v.status in ("accepted", "declined"):
            items.append({"at": v.updated_at, "kind": f"quote_{v.status}", "obj": v})
    from apps.visits.models import Visit

    for visit in Visit.objects.filter(person=person):
        items.append({"at": visit.created_at, "kind": "visit_planned", "obj": visit})
        if visit.done_at:
            items.append({"at": visit.done_at, "kind": "visit_done", "obj": visit})
    items.sort(key=lambda i: i["at"], reverse=True)
    return items[:limit]


def campaign_choices(leads):
    """[(value, label, count)] for the campaign filter on the leads list, biggest first, plus {form id: form name}.
    Leads whose ad ran in an ad account the CRM can't see have no campaign: they are grouped by their Meta form."""
    from collections import Counter

    from apps.marketing.models import MetaForm

    form_names = dict(MetaForm.objects.values_list("form_id", "name"))
    rows = list(leads.values_list("campaign_id", "campaign_name", "form_id"))
    named = {cid: name for cid, name, _form in rows if cid and name}  # Meta's CSV files have the number, not the name
    counts, labels = Counter(), {}
    for campaign_id, name, form_id in rows:
        if campaign_id or name:
            key = f"c:{campaign_id}" if campaign_id else f"n:{name}"
            label = name or named.get(campaign_id) or (
                _("Form: %(name)s") % {"name": form_names[form_id]} if form_id in form_names else _("Campaign without a name"))
        elif form_id:
            key, label = f"f:{form_id}", _("Form: %(name)s") % {"name": form_names.get(form_id, form_id)}
        else:
            key, label = "none", _("No campaign")
        counts[key] += 1
        labels[key] = label
    return [(key, labels[key], n) for key, n in counts.most_common()], form_names


def campaign_filter(value):
    """The lookup for one campaign-filter value (see campaign_choices)."""
    kind, _sep, rest = value.partition(":")
    if kind == "c":
        return {"campaign_id": rest}
    if kind == "n":
        return {"campaign_name": rest, "campaign_id": ""}
    if kind == "f":
        return {"form_id": rest, "campaign_id": "", "campaign_name": ""}
    return {"campaign_id": "", "campaign_name": "", "form_id": ""}


JOURNEY_ORDER = ["converted", "interested", "visit_planned", "travel_booked", "arrived", "in_treatment", "second_visit",
                 "completed", "returning"]


def journey_from_visits(person, today=None):
    """Where the patient stands according to their visits, or None when the visits say nothing yet."""
    today = today or timezone.localdate()
    visits = list(person.visits.all())
    open_visits = [v for v in visits if v.status != "done"]
    done = [v for v in visits if v.status == "done"]
    here = [v for v in open_visits if v.status == "booked" and v.date and v.date <= today <= (v.end_date or v.date)]
    if here:
        return "arrived" if person.international else "in_treatment"  # local patients don't travel to the clinic
    if done:
        return "second_visit" if open_visits else "completed"
    if any(v.status == "booked" for v in visits):
        return "visit_planned"
    return None


def refresh_journey(person, today=None):
    """Move the patient's journey forward from their visits. It never moves back, so a stage set by hand stays
    until the visits show real progress. After Completed (or Lost/inactive), a new booked visit means Returning."""
    profile = PatientProfile.objects.filter(person=person).first()  # fresh: never act on a stale copy
    if profile is None:
        return None
    target = journey_from_visits(person, today)
    current = profile.journey_stage
    if target is None:
        return current
    if current in ("completed", "inactive") and target in ("visit_planned", "arrived", "in_treatment", "second_visit"):
        new = "returning"  # a new visit after the treatment was finished (or after being lost)
    elif current == "returning":
        new = "completed" if target == "completed" else current
    elif current == "inactive":
        new = target
    elif JOURNEY_ORDER.index(target) > JOURNEY_ORDER.index(current):
        new = target
    else:
        new = current
    if new != current:
        profile.journey_stage = new
        profile.save()
    return new


MERGE_FILL = ("first_name", "last_name", "phone", "phone_alt", "email", "photo", "date_of_birth", "nationality",
              "address", "social_handle", "allergies", "medicines", "conditions")


def _no_double_booking(keep, drop):
    """K1b (Codex's check, review_k1b_n1.py): one patient never has two overlapping planned appointments, so a merge
    that would give them two is refused before anything moves. Under both files' calendar locks, like a booking: a
    desk booking either file at the same moment waits, then is checked (or refused: the file was merged). Adjacent and
    cancelled, done or no-show appointments do not count."""
    from apps.visits.models import Appointment
    from apps.visits.services import _calendar_lock, clashes

    _calendar_lock({f"person:{keep.pk}", f"person:{drop.pk}"})
    found = []
    for appointment in (Appointment.objects.filter(visit__person=drop, status=Appointment.Status.PLANNED,
                                                    visit__archived_at__isnull=True).select_related("visit")):
        appointment.visit.person_id = keep.pk  # as it would be after the merge (not saved)
        found += [(appointment, other) for other in clashes(appointment) if other.visit.person_id == keep.pk]
    if found:
        times = ", ".join(f"{timezone.localtime(a.starts_at):%d.%m %H:%M} / {timezone.localtime(b.starts_at):%H:%M}"
                          for a, b in found)
        raise ValidationError(_("Both files have planned appointments at the same time (%(times)s). Cancel or move one "
                                "of them in the calendar, then merge again. Nothing was merged.") % {"times": times})


@transaction.atomic
def merge(keep, drop, user=None):
    """Join two files of the same person (B7), only when a person chose both (never by a shared phone or name alone):
    everything of `drop` moves to `keep` (visits, plans, appointments, documents, scan orders, payments, credit, costs,
    imported rows…), empty fields of `keep` are filled from `drop`, and `drop` is archived with merged_into = keep.
    K1b: both files locked first (in order: payments, visits and other merges wait); each record moves by its patient
    field only (a closed day, a bill or a visit's money never change), so balances and credit per currency, doctor
    attribution and the history stay as they were; Owner-only stays Owner-only. Nothing is deleted; each move and the
    merge itself are in the history."""
    from apps.audit import recorder
    from apps.clinic import waitlist
    from apps.finance import ledger

    from .models import NotDuplicate

    if keep.pk == drop.pk:
        raise ValidationError(_("Choose two different patients."))
    # Match the waiting-list booking order: settings, then the patient files.
    waitlist.lock_settings()
    for person in sorted((keep, drop), key=lambda p: p.pk):
        ledger._lock_person(person)
    keep, drop = Person.all_objects.get(pk=keep.pk), Person.all_objects.get(pk=drop.pk)  # as they are now, under the lock
    if keep.merged_into_id or drop.merged_into_id:
        raise ValidationError(_("One of them was already merged."))
    _no_double_booking(keep, drop)
    waitlist.reconcile_merge(keep, drop, user)
    for rel in Person._meta.related_objects:
        if rel.one_to_one or rel.related_model is NotDuplicate:
            continue  # the patient profile: handled below; "not the same" decisions stay with the file they were about
        for obj in rel.related_model._base_manager.filter(**{rel.field.name: drop}):
            setattr(obj, rel.field.name, keep)
            obj.save(update_fields=[rel.field.name])  # one by one, so the audit log records each move
    profile = PatientProfile.all_objects.filter(person=drop).first()
    if profile and not PatientProfile.all_objects.filter(person=keep).exists():
        profile.person = keep
        profile.save()
    elif profile:
        profile.archive()
    for field in MERGE_FILL:
        if getattr(drop, field) and not getattr(keep, field):
            setattr(keep, field, getattr(drop, field))
    if drop.phone and drop.phone not in (keep.phone, keep.phone_alt) and not keep.phone_alt:
        keep.phone_alt = drop.phone  # two numbers for one person: keep the other as the second phone
    keep.international = keep.international or drop.international
    keep.owner_only = keep.owner_only or drop.owner_only  # what only the Owner saw stays only the Owner's
    keep.save()
    keep.tags.add(*drop.tags.all())
    drop.merged_into = keep
    drop.save()
    drop.archive()
    recorder.record("update", keep, {"merged": [str(drop.pk), str(keep.pk)]})
    return keep
