"""Automatic tags: set and removed by the CRM itself, so every list can be filtered by where a person stands.

They are ordinary Tag rows with a `key`, kept true by `refresh(person)`. It runs whenever a preventiv, visit,
follow-up, expense (flight / hotel) or payment of that person is saved or removed, and every hour for the
tags that change with time (a flight that has landed, a visit that is over). Manual tags are never touched.
"""

from django.db.models.signals import post_delete, post_save
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from django.utils.translation import override

from apps.core.models import Tag

# key: label shown in the CRM (translated). Order = order on the profile.
AUTO = {
    "in_clinic": _("In the clinic now"),
    "visit_booked": _("Visit booked"),
    "flight_booked": _("Flight booked"),
    "hotel_booked": _("Hotel booked"),
    "video_booked": _("Video call booked"),
    "quote_sent": _("Preventiv sent"),
    "quote_accepted": _("Preventiv accepted"),
    "quote_expired": _("Preventiv expired"),
    "payment_due": _("Payment due"),
    "treatment_done": _("Treatment finished"),
}


def current_keys(person):
    """Which automatic tags are true for this person right now."""
    from apps.finance.models import Expense
    from apps.people.models import FollowUp
    from apps.visits.models import Visit

    today, now, keys = timezone.localdate(), timezone.now(), set()

    visits = list(Visit.objects.filter(person=person))
    open_visits = [v for v in visits if v.status != Visit.Status.DONE]
    for v in open_visits:
        if v.status == Visit.Status.BOOKED and v.date and v.date <= today <= (v.end_date or v.date):
            keys.add("in_clinic")
        elif v.status == Visit.Status.BOOKED and (v.date is None or (v.end_date or v.date) >= today):
            keys.add("visit_booked")
    if any(v.status == Visit.Status.DONE for v in visits) and not open_visits:
        keys.add("treatment_done")

    from apps.core import modules

    on = modules.enabled()  # P2c: travel and preventiv tags only while that module is in the plan; they return with it
    trips = Expense.objects.filter(person=person, category__in=["flight", "hotel"]).exclude(status=Expense.Status.CANCELLED)
    for e in trips if "travel" in on else trips.none():
        ends = e.ends_at or e.starts_at
        if (ends and ends >= now) or (not ends and e.date >= today):
            keys.add("flight_booked" if e.category == "flight" else "hotel_booked")

    if FollowUp.objects.filter(person=person, kind=FollowUp.Kind.VIDEO, status=FollowUp.Status.OPEN, due_on__gte=today).exists():
        keys.add("video_booked")

    statuses = set()
    for quotation in person.quotations.prefetch_related("versions") if "preventiva" in on else []:
        current = max(quotation.versions.all(), key=lambda v: v.version_no, default=None)
        if current:
            statuses.add(current.status)
    if "accepted" in statuses:
        keys.add("quote_accepted")
    elif "sent" in statuses:
        keys.add("quote_sent")
    elif "expired" in statuses:
        keys.add("quote_expired")

    if hasattr(person, "patient"):
        from apps.finance.services import money

        due = money(person)["due_now"]
        if due and due > 0:
            keys.add("payment_due")
    return keys


def tag_for(key):
    tag = Tag.objects.filter(key=key).first()
    if tag is None:
        with override("en"):  # stored in English; shown in the CRM's language through Tag.label
            name = str(AUTO[key])
        with_name = Tag.objects.filter(name__iexact=name).first()  # a hand-made tag with the same name becomes this one
        if with_name:
            with_name.key = key
            with_name.save(update_fields=["key"])
            return with_name
        tag = Tag.objects.create(key=key, name=name)
    return tag


def refresh(person):
    """Add the automatic tags that are true, remove the ones that are not. Returns the keys now set."""
    from apps.audit import recorder

    if person is None or person.pk is None:
        return set()
    with recorder.system():
        return _refresh(person)


def _refresh(person):
    want = current_keys(person)
    have = {t.key: t for t in person.tags.exclude(key=None)}
    for key in want - set(have):
        person.tags.add(tag_for(key))
    for key in set(have) - want:
        person.tags.remove(have[key])
    return want


def refresh_all():
    """Hourly: the tags that change with time alone (a visit that is over, a flight that has landed)."""
    from apps.people.models import Person

    count = 0
    for person in Person.objects.all():
        refresh(person)
        count += 1
    return count


def _on_change(sender, instance, raw=False, **kwargs):
    from apps.people.models import Person
    from apps.quotations.models import Quotation

    if raw:  # loading fixtures
        return
    person_id = getattr(instance, "person_id", None)
    if person_id is None and getattr(instance, "quotation_id", None):  # a preventiv version
        person_id = Quotation.all_objects.filter(pk=instance.quotation_id).values_list("person_id", flat=True).first()
    if person_id is None:
        return
    person = Person.all_objects.filter(pk=person_id).first()
    if person is not None:
        refresh(person)


def connect():
    """Called once from PeopleConfig.ready()."""
    from apps.finance.models import Expense, Payment
    from apps.people.models import FollowUp
    from apps.quotations.models import Quotation, QuotationVersion
    from apps.visits.models import Visit

    for model in (Quotation, QuotationVersion, Visit, Expense, Payment, FollowUp):
        post_save.connect(_on_change, sender=model, dispatch_uid=f"auto-tags-save-{model.__name__}")
        post_delete.connect(_on_change, sender=model, dispatch_uid=f"auto-tags-delete-{model.__name__}")
