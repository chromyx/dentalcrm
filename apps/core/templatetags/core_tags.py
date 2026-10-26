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
