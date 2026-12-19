"""ID9: exceptional actions the clinic's Owner grants and takes back per person (Settings → Users → a person).

They are Django permissions on the user (`accounts.<name>`): the Owner (superuser) always has all five, everyone else
only what was ticked for them; a change counts from the person's next click (permissions are read per request).
Pages and posts without it answer "ask an administrator" (403) and their buttons are hidden (`perms.accounts.<name>`).
Doctors' own approval of bookings outside their hours (ID6) is not one of these: the doctor still answers with their
login or code; `schedule` only lets someone answer for the doctor."""

from functools import wraps

from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.utils.translation import gettext_lazy as _

CHOICES = [
    ("refunds", _("Refunds: give a patient's unused credit back")),
    ("closed_day", _("Corrections: change or remove a saved payment, also on a closed day")),
    ("merge", _("Merge two patient files")),
    ("export", _("Exports: Excel, CSV and a patient's ZIP")),
    ("schedule", _("Schedule: agree to a booking outside a doctor's hours for the doctor")),
]
NAMES = [name for name, _label in CHOICES]


def has(user, name):
    return user.has_perm(f"accounts.{name}")


def require(user, name):
    if not has(user, name):
        from apps.people.access import ADMIN

        raise PermissionDenied(ADMIN)


def required(name):
    def decorator(view):
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            require(request.user, name)
            return view(request, *args, **kwargs)
        return wrapper
    return decorator


def held(user):
    """The privileges given to this person (the Owner's own are implied, never stored)."""
    if not user.pk:
        return set()
    return set(user.user_permissions.filter(content_type__app_label="accounts", codename__in=NAMES)
               .values_list("codename", flat=True))


def _labels(names):
    return ", ".join(str(label) for name, label in CHOICES if name in names) or "—"


@transaction.atomic
def grant(user, names, reason=""):
    """Give this person exactly these privileges. One history entry: the old and the new set and the reason (who and
    when come with every entry). Nothing changes, nothing is written, when the set is the same."""
    from django.contrib.auth.models import Permission

    from apps.audit import recorder

    names, before = set(names) & set(NAMES), held(user)
    if names == before:
        return False
    perms = {p.codename: p for p in Permission.objects.filter(content_type__app_label="accounts", codename__in=NAMES)}
    with recorder.system():  # the single entry below says it all, with the reason
        user.user_permissions.remove(*(perms[n] for n in before - names))
        user.user_permissions.add(*(perms[n] for n in names - before))
    for cache in ("_perm_cache", "_user_perm_cache"):  # this same object sees the change too
        user.__dict__.pop(cache, None)
    recorder.record("update", user, {"privileges": [_labels(before), _labels(names)],
                                     "reason": [None, reason.strip()[:200] or None]})
    return True
