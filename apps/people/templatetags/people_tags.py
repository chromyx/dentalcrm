from django import template

from apps.people.services import format_phone

register = template.Library()


@register.filter
def phone(value):
    """+393451234567 -> +39 345 123 4567"""
    return format_phone(value)
