"""A printed QR opens only the original treatment report for up to 30 days."""
import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings
from django.contrib.auth.decorators import login_not_required
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.utils.crypto import salted_hmac
from django.views.decorators.http import require_safe

from apps.quotations.chart_link import origin, qr
from .models import Visit


def cipher():
    key = salted_hmac("kartela.visit.pdf.v1", origin(), algorithm="sha256").digest()
    return Fernet(base64.urlsafe_b64encode(key))


def eligible(visit):
    return (origin() and not settings.KARTELA_OPERATOR and visit.pk and not visit.is_archived
            and not visit.person.is_archived and visit.status == Visit.Status.DONE
            and getattr(getattr(visit, "receipt", None), "public", True))


def payload(visit, language):
    rows = [(i.pk, i.name, i.teeth, i.quantity, str(i.unit_price), i.is_included) for i in visit.items.all()]
    data = (visit.person_id, visit.updated_at.isoformat(), visit.person.display_name, rows, str(visit.total))
    digest = hashlib.sha256(repr(data).encode()).hexdigest()[:24]
    return f"{visit.pk}:{language}:{digest}".encode()


def link(visit, language, token=None):
    if not eligible(visit):
        return {}
    token = token or cipher().encrypt(payload(visit, language)).decode().rstrip("=")
    url = origin() + reverse("patient_visit", args=[token])
    return {"visit_url": url, "visit_qr": qr(url)}


@login_not_required
@require_safe
def patient_visit(request, token):
    from .pdf import render_pdf

    if not origin() or settings.KARTELA_OPERATOR or len(token) > 300:
        raise Http404
    try:
        raw = cipher().decrypt((token + "=" * (-len(token) % 4)).encode(), ttl=30 * 86400)
        pk, language, _ = raw.decode().split(":")
        pk = int(pk)
    except (InvalidToken, ValueError):
        raise Http404
    visit = get_object_or_404(Visit.objects.select_related("person").prefetch_related("items"), pk=pk)
    if not eligible(visit) or raw != payload(visit, language):
        raise Http404
    response = HttpResponse(render_pdf(visit, language, token=token), content_type="application/pdf")
    response["Cache-Control"] = "private, no-store"
    response["X-Robots-Tag"] = "noindex, nofollow"
    response["Referrer-Policy"] = "no-referrer"
    return response
