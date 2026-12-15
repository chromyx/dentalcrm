"""Preventiv PDF (spec §10). The look follows the clinic's own preventivs; colours come from Settings."""

import base64
import logging
import re
import unicodedata

from django.core.files.base import ContentFile
from django.template.loader import render_to_string
from django.utils import timezone, translation
from weasyprint import HTML

from apps.core.models import ClinicSettings

from . import chart_link, totals as calc
from .totals import ZERO


def _logo_data_uri(clinic):
    """The logo is private, so it is embedded in the PDF instead of being fetched by URL."""
    if not clinic.logo:
        return ""
    try:
        with clinic.logo.open("rb") as f:
            data = f.read()
    except Exception as exc:  # a missing or unreadable logo never stops a PDF: it is made without the logo
        logging.getLogger(__name__).warning("Logo %s could not be read: %s", clinic.logo.name, exc)
        return ""
    mime = "image/png" if data[:8] == b"\x89PNG\r\n\x1a\n" else "image/webp" if data[8:12] == b"WEBP" else "image/jpeg"
    return f"data:{mime};base64,{base64.b64encode(data).decode()}"


CLOSING = ("materials", "warranty")  # every preventiv ends with quality, then warranty (clinic's rule, 2026-10-26)


def closing_texts(version):
    """The preventiv's texts, with "Materials and quality" and "Warranty" always at the end: taken from the
    preventiv when it has them, otherwise from the library in the preventiv's language."""
    from apps.catalogue.models import TextBlock

    texts = list(version.texts.select_related("source"))
    kind = {t.pk: (t.source.kind if t.source else "") for t in texts}
    body = [t for t in texts if kind[t.pk] not in CLOSING]
    closing = []
    for k in CLOSING:
        own = [t for t in texts if kind[t.pk] == k]
        if own:
            closing += own
        elif version.language != "sq":  # the library has no Albanian texts yet (see create_quotation)
            block = TextBlock.objects.filter(active=True, kind=k).order_by("order", "pk").first()
            if block:
                closing.append({"title": block.tr("title", version.language), "body": block.tr("body", version.language)})
    return body, closing


def filename(version):
    """DDC1026-MF-v2.pdf, plus the patient name made filename-safe."""
    name = unicodedata.normalize("NFKD", version.quotation.person.display_name).encode("ascii", "ignore").decode()
    name = re.sub(r"[^A-Za-z0-9]+", "_", name).strip("_")[:40]
    ref = version.quotation.reference + (f"-v{version.version_no}" if version.version_no > 1 else "")
    return f"{ref}{'-' + name if name else ''}.pdf"


UNIT_SUFFIX = {"gram": "per gram", "session": "per session", "arch": "per arch"}


def price_list(language, cents=True, lek_rate=None):
    """The whole price list for the last page of every preventiv (clinic's rule, 2026-11-18): active treatments with a
    price, by category, in the preventiv's language. Treatments that are always included (price 0) are left out.
    In Albanian (local patients) it is the lek price list, like Klinika."""
    from apps.catalogue.models import Service

    from .templatetags.money import format_money

    groups, current = [], None
    services = (Service.objects.filter(active=True, included=False, price__gt=0).select_related("category")
                .order_by("category__order", "category__pk", "order", "pk"))
    for s in services:
        price = format_money(s.price, s.currency, language, cents=cents)
        if language == "sq":
            lek = s.lek_price(lek_rate)
            if lek is None:
                continue
            price = format_money(lek, "ALL", language, cents=False)
        key = s.category_id
        if current is None or current["key"] != key:
            current = {"key": key, "name": s.category.tr("name", language) if s.category else "", "items": []}
            groups.append(current)
        current["items"].append({"name": s.tr("name", language), "price": price,
                                 "unit": s.unit if s.unit in UNIT_SUFFIX else "", "note": s.price_list_note})
    return groups


UPPER = set(range(11, 19)) | set(range(21, 29))
LOWER = set(range(31, 39)) | set(range(41, 49))


def _arch(line):
    teeth = {int(t) for t in (line.teeth or []) if str(t).isdigit()}
    if teeth and teeth <= UPPER:
        return "upper"
    if teeth and teeth <= LOWER:
        return "lower"
    return "other"


def quote_blocks(result, version):
    """Page 1 (clinic's reference form, 2026-11-26): general lines first, then upper arch, lower arch and extra costs.
    Each line shows its standard price per unit (crossed out, when the preventiv shows standard prices) and the price the
    patient pays; included lines say Free. Line totals use the promo price, so subtotal − discount = total
    (owner, 2026-11-27: "3800 standard, 1800 promo" must both be on the row)."""
    from django.utils.translation import gettext as _

    from .totals import rnd

    cur = version.currency
    names = {"other": "", "upper": _("Upper arch"), "lower": _("Lower arch"), "extras": _("Extra costs")}
    blocks = []
    for r in result["options"]:
        groups = {"other": [], "upper": [], "lower": []}
        subtotal = ZERO
        for line in r["lines"]:  # with options: the shared lines plus this option's own
            unit = None if line.is_included else line.unit_price
            standard = line.standard_price if version.show_standard_prices and line.standard_price and line.standard_price != unit else None
            amount = ZERO if line.is_included else rnd(unit * line.quantity, cur)
            subtotal += amount
            groups[_arch(line)].append({"name": line.name, "teeth": line.teeth, "description": line.description,
                                        "quantity": line.quantity, "standard": standard, "unit": unit, "amount": amount,
                                        "free": line.is_included})
        out = [{"name": names[k], "rows": rows} for k, rows in groups.items() if rows]
        if r["extras"]:
            out.append({"name": names["extras"], "rows": [{"name": e.name, "quantity": 1, "unit": e.amount, "amount": e.amount,
                                                           "free": False} for e in r["extras"]]})
            subtotal += r["extras_total"]
        discount = subtotal - r["total"] if subtotal > r["total"] else ZERO
        blocks.append({"label": r["label"], "groups": out, "subtotal": subtotal, "discount": discount, "total": r["total"],
                       "standard": r["standard"] if r["savings"] else None, "savings": r["savings"]})
    return blocks


def _age(person, on):
    born = person.date_of_birth
    if not born:
        return None
    return on.year - born.year - ((on.month, on.day) < (born.month, born.day))


def _country(person, language):
    """The patient's country in the PDF's language, from the phone prefix; else the nationality stored."""
    import phonenumbers
    from phonenumbers import geocoder

    try:
        region = phonenumbers.region_code_for_number(phonenumbers.parse(person.phone)) if person.phone else None
        if region and region != "ZZ":
            return geocoder._region_display_name(region, language) or person.nationality
    except Exception:
        pass
    return person.nationality


def _prepared_by():
    """Who made the PDF: the logged-in person's name (none for the shared login without a name)."""
    from apps.audit.recorder import _current_user

    user = _current_user.get()
    if not user or not getattr(user, "is_authenticated", False):
        return ""
    return user.get_full_name().strip()


def _lek_rate(version):
    from apps.core.models import ExchangeRate

    rate = ExchangeRate.current()
    return version.rate_used or (rate.all_per_eur if rate else None)


def render_html(version, draft=False):
    clinic = ClinicSettings.get()
    language = version.language
    result = calc.compute(version)

    for r in result["options"]:  # "RISPARMIO: € 1.890 | 54,3%"
        if r["savings"] and r["standard"]:
            pct = f"{(r['savings'] * 100 / r['standard']):.1f}"
            r["savings_pct"] = pct.replace(".", ",") if language == "it" else pct
    date = timezone.localtime(version.sent_at).date() if version.sent_at else timezone.localdate()
    body, closing = closing_texts(version)
    logo = _logo_data_uri(clinic)

    with translation.override(language):
        return render_to_string("quotations/pdf.html", {
            **chart_link.context(version, draft),
            "version": version, "person": version.quotation.person, "clinic": clinic, "result": result,
            "texts": body, "closing": closing, "logo": logo, "draft": draft,
            "date": date, "valid_until": version.valid_until or date + timezone.timedelta(days=version.valid_days),
            "currency": version.currency, "pdf_lang": language, "cents": clinic.pdf_show_cents,
            "multi": result["options"][0]["option"] is not None,  # any option, even just one, uses the option layout
            "show_standard": version.show_standard_prices,
            "price_list": price_list(language, cents=clinic.pdf_show_cents, lek_rate=_lek_rate(version)),
            "quote_blocks": quote_blocks(result, version),
            "whatsapp": re.sub(r"\D", "", clinic.phone or ""),
            "age": _age(version.quotation.person, date), "city": "", "country": _country(version.quotation.person, language),
            "prepared_by": _prepared_by(),
            "website": re.sub(r"^https?://(www\.)?", "", clinic.website or "").rstrip("/"),
            "clinic_place": (clinic.address or "").strip().splitlines()[-1].strip() if (clinic.address or "").strip() else "",
        })


def render_pdf(version, draft=False):
    pdf = HTML(string=render_html(version, draft=draft)).write_pdf()
    return pdf if version.language == "sq" else with_warranty(pdf)  # the warranty PDF is the Italian one


def with_warranty(pdf_bytes):
    """The clinic's warranty PDF (Settings) added as the last pages. A missing or unreadable warranty never stops
    a preventiv: it is then made without it, and the problem is logged."""
    import io

    from pypdf import PdfReader, PdfWriter

    clinic = ClinicSettings.get()
    if not clinic.warranty_pdf:
        return pdf_bytes
    try:
        with clinic.warranty_pdf.open("rb") as f:
            warranty = PdfReader(io.BytesIO(f.read()))
        writer = PdfWriter(clone_from=PdfReader(io.BytesIO(pdf_bytes)))
        writer.append(warranty)
        out = io.BytesIO()
        writer.write(out)
        return out.getvalue()
    except Exception as exc:
        logging.getLogger(__name__).warning("Warranty PDF %s could not be added: %s", clinic.warranty_pdf.name, exc)
        return pdf_bytes


def store_pdf(version):
    """Create the final PDF once, at sending time. It is never regenerated afterwards."""
    if version.pdf and version.pdf.storage.exists(version.pdf.name):
        return version.pdf  # a lost file is made again from the locked content, which never changes
    # shortcut: a rebuilt file takes today's price list page and "Prepared by" from whoever opens it (only when the stored
    # file is lost; restore it from the backups instead); freeze both on the version if rebuilding becomes common.
    version.pdf.save(filename(version), ContentFile(render_pdf(version)), save=True)
    return version.pdf
