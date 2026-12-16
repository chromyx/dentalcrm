"""Who may open a person:
- people who came only from Older leads are the Owner's (clinic, 2026-10-28);
- leads are for Admin and Owner; once a lead becomes a patient, everyone works with them: a patient is a patient,
  wherever they came from (owner, 2026-12-11, replacing the local/international split of that morning).
Owner-only people don't exist for anyone else. Staff who reach a lead or an Admin page (an old link)
get a page saying to ask an administrator (owner, 2026-12-11), never a bare "not found"."""

from functools import wraps

from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.shortcuts import get_object_or_404


def is_admin(user):
    """Admin or Owner (Staff are neither)."""
    return user.is_staff or user.is_superuser


def admin_only(view):
    """Pages Staff never open (leads, finances, campaigns): "ask an administrator" for them."""
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not is_admin(request.user):
            raise PermissionDenied(ADMIN)
        return view(request, *args, **kwargs)
    return wrapper


ADMIN = "admin"  # tells the 403 page to say "ask an administrator"


def can_see(user, person):
    if person.owner_only and not user.is_superuser:
        return False
    return is_admin(user) or not only_a_lead(person)


def only_a_lead(person):
    """A lead that has not become a patient (yet): the Admins' work."""
    from .models import Lead

    return not hasattr(person, "patient") and Lead.all_objects.filter(person=person).exists()


def check(request, person):
    """The person; "not found" for someone else's Owner-only person, "ask an administrator" for Staff and a lead."""
    if person.owner_only and not request.user.is_superuser:
        raise Http404
    if not can_see(request.user, person):
        raise PermissionDenied(ADMIN)
    from apps.core import modules

    if not modules.on("leads") and only_a_lead(person):
        raise PermissionDenied(modules.refusal("leads"))  # P2c: kept, not shown, while Leads is off
    return person


def person_for(request, pk, queryset=None):
    """The person with this number, or "not found" when this user may not see them."""
    from .models import Person

    return check(request, get_object_or_404(queryset if queryset is not None else Person, pk=pk))


def visible_people(request, queryset, prefix=""):
    """A list of people (or of things with a person: prefix "person__") without those this user may not see."""
    user = request.user
    if not user.is_superuser:
        queryset = queryset.filter(**{f"{prefix}owner_only": False})
    return without_leads(queryset, prefix) if not is_admin(user) else leads_if_on(queryset, prefix)


def without_leads(queryset, prefix=""):
    """The same list without people who are only a lead."""
    from django.db.models import Exists, OuterRef

    from .models import Lead

    return queryset.exclude(Exists(Lead.all_objects.filter(person=OuterRef(f"{prefix}pk"))),
                            **{f"{prefix}patient__isnull": True})


def leads_if_on(queryset, prefix=""):
    """P2c: nobody sees people who are only a lead while Leads is off (lists made without a request: the calendar)."""
    from apps.core import modules

    return queryset if modules.on("leads") else without_leads(queryset, prefix)
