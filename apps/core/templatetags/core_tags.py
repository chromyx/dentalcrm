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
def show_link(filters, show):
    """Query string for a quick filter chip: same search, tag and sort, this filter (or none), first page."""
    from urllib.parse import urlencode

    return urlencode({k: v for k, v in {**filters, "show": show}.items() if v})


@register.simple_tag
def sort_link(filters, key):
    """Query string for a sortable column heading: same filters, this column, reversed when it is already on."""
    from urllib.parse import urlencode

    current = filters.get("sort", "")
    sort = f"-{key}" if current == key else key
    return urlencode({k: v for k, v in {**filters, "sort": sort}.items() if v})
