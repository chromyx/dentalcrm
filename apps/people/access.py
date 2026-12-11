"""Who may open a person:
- people who came only from Older leads are the Owner's (clinic, 2026-10-28);
- international patients are for Admin and Owner only: Staff work with local patients (owner, 2026-12-11).
For everyone else such a person doesn't exist, on any page that opens them or something of theirs."""

from functools import wraps

from django.http import Http404
from django.shortcuts import get_object_or_404


def is_admin(user):
    """Admin or Owner (Staff are neither)."""
    return user.is_staff or user.is_superuser


def admin_only(view):
    """Pages Staff never open (leads, finances, campaigns): "not found" for them."""
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not is_admin(request.user):
            raise Http404
        return view(request, *args, **kwargs)
    return wrapper


def can_see(user, person):
    if person.owner_only and not user.is_superuser:
        return False
    return is_admin(user) or not person.international


def check(request, person):
    """The person, or "not found" when this user may not see them."""
    if not can_see(request.user, person):
        raise Http404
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
    if not is_admin(user):
        queryset = queryset.filter(**{f"{prefix}international": False})
    return queryset
