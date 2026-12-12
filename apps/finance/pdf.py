"""Payment receipt PDF, in the clinic's PDF style and the patient's language."""

import re
import unicodedata

from django.template.loader import render_to_string
from django.utils import timezone, translation
from weasyprint import HTML

from apps.core.models import ClinicSettings
from apps.quotations.pdf import _logo_data_uri


def receipt_filename(payment):
    name = unicodedata.normalize("NFKD", payment.person.display_name).encode("ascii", "ignore").decode()
    name = re.sub(r"[^A-Za-z0-9]+", "_", name).strip("_")[:40]
    return f"{payment.number}{'-' + name if name else ''}.pdf"


def statement_filename(doctor, start):
    name = unicodedata.normalize("NFKD", doctor.name).encode("ascii", "ignore").decode()
    name = re.sub(r"[^A-Za-z0-9]+", "_", name).strip("_")[:40]
    return f"Statement-{name}{start:-%Y-%m}.pdf" if start else f"Statement-{name}.pdf"


def statement_pdf(statement):
    """A doctor's statement for a period (Finances → Doctors → PDF), in the language of the screen."""
    clinic = ClinicSettings.get()
    html = render_to_string("finance/statement_pdf.html", {
        **statement, "clinic": clinic, "logo": _logo_data_uri(clinic), "pdf_lang": translation.get_language(),
        "printed_on": timezone.localdate()})
    return HTML(string=html).write_pdf()


def receipt_pdf(payment, language=None):
    clinic = ClinicSettings.get()
    language = language or payment.person.preferred_language or "it"
    with translation.override(language):
        html = render_to_string("finance/receipt_pdf.html", {
            "payment": payment, "person": payment.person, "clinic": clinic, "logo": _logo_data_uri(clinic),
            "currency": payment.currency, "pdf_lang": language, "cents": True, "printed_on": timezone.localdate(),
        })
    return HTML(string=html).write_pdf()
