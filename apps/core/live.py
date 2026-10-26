"""Working together on the same record.

- Presence: every open patient, visit or preventiv page tells the server "I'm here" every 20 seconds
  (static/js/app.js → core:alive). The answer lists the other people on the same page, shown as a banner.
  It also keeps an active session alive; a session nobody touches for 30 minutes ends (settings.SESSION_COOKIE_AGE).
- No silent overwrite: an edit form carries a fingerprint of what it showed. If the record changed before it was
  saved, the save is stopped, the typed changes stay on screen, and the message says who changed it and when.
"""

import hashlib

from django.core.cache import cache
from django.utils import timezone

SEEN_SECONDS = 45  # someone counts as "on this page" for this long after their last sign of life


def here(request, path):
    """Note that this user is on `path`; return the names of the others there now."""
    key = f"live:{hashlib.sha1(path.encode()).hexdigest()}"
    now = timezone.now().timestamp()
    seen = {uid: v for uid, v in (cache.get(key) or {}).items() if now - v[1] < SEEN_SECONDS}
    me = request.user
    seen[me.pk] = (me.get_full_name() or me.username, now)
    cache.set(key, seen, SEEN_SECONDS * 2)
    return sorted(name for uid, (name, _at) in seen.items() if uid != me.pk)


def fingerprint(*values):
    """A short code for "what the form showed": the record's last-saved time, or the values of the edited fields."""
    return hashlib.sha256("|".join(str(v) for v in values).encode()).hexdigest()[:16]


def form_fingerprint(instance, fields):
    return fingerprint(*(getattr(instance, name, "") for name in sorted(fields)))


def changed_since(request, current):
    """True when the page was opened on an older state than `current` (a fingerprint)."""
    shown = request.POST.get("seen_version", "")
    return bool(shown) and shown != current


def last_change(instance):
    """(who, when) of the latest recorded change to this record, for the message."""
    from django.contrib.contenttypes.models import ContentType

    from apps.audit.models import AuditLog

    log = (AuditLog.objects.filter(content_type=ContentType.objects.get_for_model(type(instance)), object_id=str(instance.pk))
           .order_by("-at").first())
    return (log.user_label, timezone.localtime(log.at)) if log else ("", None)


def conflict_message(instance):
    from django.utils.translation import gettext as _

    who, when = last_change(instance)
    if who and when:
        return _("%(who)s saved this at %(time)s, after you opened it. Nothing of yours was saved yet: your changes "
                 "are still here. Check what changed, then save again.") % {"who": who, "time": when.strftime("%H:%M")}
    return _("Someone else saved this after you opened it. Nothing of yours was saved yet: your changes are still "
             "here. Check what changed, then save again.")
