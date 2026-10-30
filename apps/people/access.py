"""Who may open a person (clinic, 2026-10-28): people who came only from Older leads are the Owner's; for Admin and
Staff they don't exist, on any page that opens a person by number."""

from django.http import Http404
from django.shortcuts import get_object_or_404


def person_for(request, pk, queryset=None):
    """The person with this number, or "not found" when it is the Owner's only and the user is not the Owner."""
    from .models import Person

    person = get_object_or_404(queryset if queryset is not None else Person, pk=pk)
    if person.owner_only and not request.user.is_superuser:
        raise Http404
    return person


def visible_people(request, queryset):
    """A list of people without the Owner's only ones, unless the user is the Owner."""
    return queryset if request.user.is_superuser else queryset.filter(owner_only=False)
