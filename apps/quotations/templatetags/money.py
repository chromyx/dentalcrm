from decimal import Decimal, InvalidOperation

from django import template
from django.utils.translation import get_language

register = template.Library()


def format_money(amount, currency="EUR", language=None, cents=True):
    """€ 1.200,00 (Italian) · €1,200.00 (English) · ALL 270.750 (lek has no cents)."""
    if amount in (None, ""):
        return ""
    try:
        amount = Decimal(str(amount))
    except InvalidOperation:
        return str(amount)
    language = (language or get_language() or "en")[:2]
    places = 0 if currency == "ALL" or not cents else 2
    sign = "-" if amount < 0 else ""
    text = f"{abs(amount):,.{places}f}"  # 1,234.56
    if language in ("it", "sq") or currency == "ALL":
        text = text.replace(",", "_").replace(".", ",").replace("_", ".")
    if currency == "ALL" and language == "sq":
        return f"{sign}{text} Lek"
    if currency == "ALL":
        return f"{sign}ALL {text}"
    if currency == "USD":  # F1: dollars received at the desk
        return f"{sign}$ {text}" if language == "it" else f"{sign}${text}"
    return f"{sign}€ {text}" if language == "it" else f"{sign}€{text}"


@register.simple_tag
def money(amount, currency="EUR", language=None):
    return format_money(amount, currency, language)


@register.filter
def eur(amount):
    return format_money(amount, "EUR")


@register.simple_tag(takes_context=True)
def pm(context, amount):
    """Money on the PDF: the preventiv's own currency and language, and the clinic's cents setting."""
    return format_money(amount, context["currency"], context["pdf_lang"], cents=context["cents"])


@register.simple_tag
def visit_label(number):
    from django.utils.translation import gettext as _

    names = {1: _("First visit"), 2: _("Second visit"), 3: _("Third visit")}
    if number is None:
        return _("Other treatments")
    return names.get(number) or _("Visit %(n)s") % {"n": number}
