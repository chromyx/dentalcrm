"""Small template helpers used across the CRM."""

from django import template

register = template.Library()


@register.filter
def get_item(mapping, key):
    """{{ counts|get_item:slug }}: a value from a dictionary by a key held in a variable."""
    try:
        return mapping[key]
    except (KeyError, TypeError):
        return None


@register.simple_tag
def sort_link(filters, key):
    """Query string for a sortable column heading: same filters, this column, reversed when it is already on."""
    from urllib.parse import urlencode

    current = filters.get("sort", "")
    sort = f"-{key}" if current == key else key
    return urlencode({k: v for k, v in {**filters, "sort": sort}.items() if v})


@register.filter
def app_short_name(name, limit=12):
    """The clinic's name as short as a phone home screen shows it: whole words up to `limit` letters
    ("BRIGHT SMILE DENTAL CLINIC" → "BRIGHT SMILE"); "Kartela" when the clinic has no name yet."""
    words, short = (name or "").split(), ""
    for word in words:
        candidate = f"{short} {word}".strip()
        if len(candidate) > limit:
            break
        short = candidate
    return short or (words[0][:limit] if words else "Kartela")
