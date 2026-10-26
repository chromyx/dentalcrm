from django import template

from apps.people.services import format_phone

register = template.Library()


@register.filter
def phone(value):
    """+393451234567 -> +39 345 123 4567"""
    return format_phone(value)


@register.filter
def ago(moment):
    """How long ago, short: "5 min", "3 h", "2 days" (for lead cards on a phone)."""
    from django.utils import timezone
    from django.utils.translation import gettext as _
    from django.utils.translation import ngettext

    if not moment:
        return ""
    minutes = max(int((timezone.now() - moment).total_seconds() // 60), 0)
    if minutes < 1:
        return _("just now")
    if minutes < 60:
        return _("%(n)s min ago") % {"n": minutes}
    hours = minutes // 60
    if hours < 24:
        return _("%(n)s h ago") % {"n": hours}
    days = hours // 24
    return ngettext("%(n)s day ago", "%(n)s days ago", days) % {"n": days}
