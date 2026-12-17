from urllib.parse import quote

from django import template
from django.utils import timezone, translation
from django.utils.translation import gettext as _

register = template.Library()


@register.inclusion_tag("clinic/_desk.html", takes_context=True)
def desk(context, active):
    """Klinika's front desk as one row of tabs (owner, 2026-12-17): every desk page one tap from the others, with
    what waits on each. Counts only rows this login may see."""
    from apps.clinic.desk import items

    return {"active": active, "items": items(context["request"])}


@register.simple_tag
def wa_message(person, kind, when=None, doctor=None):
    """A wa.me link with the message already written in Albanian (as the reminders on Klinika): staff press Send.
    Empty without a phone number."""
    from apps.clinic.views import PRINT_LANGUAGE
    from apps.core.models import ClinicSettings

    if not person.whatsapp_url:
        return ""
    values = {"name": person.first_name or person.display_name, "clinic": ClinicSettings.get().name,
              "when": timezone.localtime(when).strftime("%d.%m %H:%M") if when else "", "doctor": doctor or ""}
    with translation.override(PRINT_LANGUAGE):
        text = {
            "ask": _("Hello %(name)s, this is %(clinic)s. We got your message about the appointment of %(when)s. "
                     "Which day and time suit you better?"),
            "offer": _("Hello %(name)s, this is %(clinic)s. We can see you on %(when)s instead. Does it suit you?"),
            "slot": _("Hello %(name)s, this is %(clinic)s. A place opened on %(when)s with %(doctor)s. "
                      "Would you like it?"),
        }[kind] % values
    return f"{person.whatsapp_url}?text={quote(text)}"
