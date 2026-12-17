from django import template
from apps.quotations.chart_link import branding

register = template.Library()
register.simple_tag(branding)
