"""Visit PDF: the treatments carried out at a visit (or planned, before it is done), in the clinic's PDF style."""

import re
import unicodedata

from django.template.loader import render_to_string
from django.utils import timezone, translation
from weasyprint import HTML

from apps.core.models import ClinicSettings
from .report_link import link
from apps.quotations.pdf import _logo_data_uri


def filename(visit):
    name = unicodedata.normalize("NFKD", visit.person.display_name).encode("ascii", "ignore").decode()
    name = re.sub(r"[^A-Za-z0-9]+", "_", name).strip("_")[:40]
    return f"Visit{visit.number}{'-' + name if name else ''}.pdf"


def render_html(visit, language=None, token=None):
    clinic = ClinicSettings.get()
    language = language or visit.person.preferred_language or "it"
    items = list(visit.items.all())
    with translation.override(language):
        return render_to_string("visits/pdf.html", {
            "visit": visit, "person": visit.person, "clinic": clinic, "items": items, "logo": _logo_data_uri(clinic),
            "subtotal": visit.subtotal, "discount": visit.subtotal - visit.total, "total": visit.total,
            "currency": visit.currency, "cents": clinic.pdf_show_cents, "pdf_lang": language,
            "done": visit.status == visit.Status.DONE, "printed_on": timezone.localdate(),
            **link(visit, language, token), "show_teeth": any(i.teeth for i in items),
        })


def render_pdf(visit, language=None, token=None):
    return HTML(string=render_html(visit, language, token)).write_pdf()
