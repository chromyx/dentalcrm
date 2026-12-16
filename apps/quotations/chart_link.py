"""Patient document links. Possession opens one sent document, never the chart."""
import base64
import hashlib
import re
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit

import segno
from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings
from django.contrib.auth.decorators import login_not_required
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.utils import timezone
from django.utils.crypto import salted_hmac
from django.views.decorators.http import require_safe

from .models import QuotationVersion


def origin():
    url = settings.KARTELA_PUBLIC_ORIGIN.rstrip("/")
    return url if re.fullmatch(r"https://[a-z0-9-]+(?:\.[a-z0-9-]+)+", url) else ""


def cipher():
    key = salted_hmac("kartela.quote.pdf.v1", origin(), algorithm="sha256").digest()
    return Fernet(base64.urlsafe_b64encode(key))


def enabled(v):
    return (settings.QUOTE_QR and origin() and not settings.KARTELA_OPERATOR and v.locked_at and v.sent_at
            and v.status in ("sent", "accepted") and v.valid_until and v.valid_until >= timezone.localdate()
            and not v.quotation.is_archived and not v.quotation.person.is_archived)


def payload(v):
    return f"{v.pk}:{v.quotation.person_id}:{int(v.sent_at.timestamp()*1000000)}".encode()


def context(version, draft):
    if draft or not enabled(version):
        return {}
    token = cipher().encrypt(payload(version)).decode().rstrip("=")
    url = origin() + reverse("patient_quotation", args=[token])
    return {"chart_url": url, "chart_qr": qr(url)}


def qr(url):
    return segno.make_qr(url, error="m").png_data_uri(scale=6, border=4)


@login_not_required
@require_safe
def patient_quotation(request, token):
    if not origin() or settings.KARTELA_OPERATOR or len(token) > 300:
        raise Http404
    try:
        raw = cipher().decrypt((token + "=" * (-len(token) % 4)).encode())
        pk = int(raw.split(b":", 1)[0])
    except (InvalidToken, ValueError):
        raise Http404
    v = get_object_or_404(QuotationVersion.objects.select_related("quotation__person"), pk=pk)
    if not enabled(v) or payload(v) != raw or not v.pdf:
        raise Http404
    try:
        response = FileResponse(v.pdf.open("rb"), filename="Kartela.pdf", content_type="application/pdf")
    except FileNotFoundError:
        raise Http404
    response["Cache-Control"] = "private, no-store"
    response["X-Robots-Tag"] = "noindex, nofollow"
    response["Referrer-Policy"] = "no-referrer"
    return response


@lru_cache(maxsize=1)
def assets():
    folder = Path(__file__).parent / "pdf_assets"
    def uri(name, mime):
        return f"data:{mime};base64," + base64.b64encode((folder / name).read_bytes()).decode()
    return {**{f"font{w}": uri(f"inter-latin-{w}-normal.woff", "font/woff") for w in (400, 600, 700)},
            "mark": uri("kartela-mark.svg", "image/svg+xml")}


def branding(clinic, logo, receipt=None, public_url=""):
    data = {**assets(), "issuer": clinic.legal_name, "nipt": clinic.tax_id,
            "sheet": hashlib.sha256((logo or "").encode()).hexdigest() ==
            "2b3d67f7a866c0dba532dd39d61818adba67655048b51440cecff22d6775925f"}
    if (settings.DREAM_PREVENTIV and clinic.name.strip().casefold() == "dream dental clinic"
            and clinic.tax_id.strip() in ("", "K31629026K")
            and clinic.legal_name.strip().casefold() in ("", "enkeleda jemin")):
        data.update(issuer="Enkeleda Jemin", nipt="K31629026K")
    if receipt and receipt.public:
        url = origin() + reverse("clinic:public_receipt", args=[receipt.token]) if origin() else public_url
        if url:
            query = urlsplit(public_url).query
            if origin() and query in ("lang=it", "lang=en"):
                url += f"?{query}"
            data.update(url=url, qr=qr(url))
    return data
