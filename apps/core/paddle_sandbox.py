"""Paddle sandbox adapter. Only explicitly configured synthetic .test installations."""
import hashlib
import hmac
import json
import os
import re
import time
from datetime import datetime, timedelta
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from django.conf import settings
from django.contrib.auth.decorators import login_not_required
from django.core import signing
from django.db import transaction
from django.http import Http404, HttpResponse, JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from . import control
from .models import ManagedClinic
from .views_control import operator_required


def configured():
    return (settings.KARTELA_OPERATOR and settings.KARTELA_OPERATOR_ID
            and os.getenv("PADDLE_SANDBOX_KEY", "").startswith("pdl_sdbx_apikey_")
            and os.getenv("PADDLE_SANDBOX_SECRET") and os.getenv("PADDLE_TEST_INSTALLATION"))


def api(path, payload=None):
    headers = {"Authorization": "Bearer " + os.environ["PADDLE_SANDBOX_KEY"], "Content-Type": "application/json"}
    body = json.dumps(payload).encode() if payload else None
    with urlopen(Request("https://sandbox-api.paddle.com/" + path, body, headers), timeout=6) as response:
        return json.load(response)["data"]


def contract(clinic):
    price = os.getenv("PADDLE_SANDBOX_" + clinic.plan.upper(), "")
    if (clinic.archived_at or clinic.free_pilot or clinic.pilot_pending or not clinic.identity_confirmed_at
            or not clinic.installation_id or clinic.installation_id != os.getenv("PADDLE_TEST_INSTALLATION")
            or not (urlsplit(clinic.url).hostname or "").endswith(".test")
            or not clinic.plan or not clinic.requested_price or not price.startswith("pri_")):
        raise ValueError
    return [clinic.pk, clinic.installation_id, clinic.config_version, price, int(clinic.requested_price * 100)]


@operator_required
@require_POST
def checkout(request, pk):
    if not configured():
        raise Http404
    try:
        terms = contract(ManagedClinic.objects.get(pk=pk))
        data = api("transactions", {"items": [{"price_id": terms[3], "quantity": 1}],
                                    "currency_code": "EUR", "collection_mode": "automatic",
                                    "custom_data": {"kartela": signing.dumps(terms, salt="paddle-sandbox")}})
        url = data["checkout"]["url"]
        if not url or urlsplit(url).scheme != "https":
            raise ValueError
    except (ValueError, TypeError, KeyError, ManagedClinic.DoesNotExist):
        return HttpResponse(status=409)
    except (URLError, TimeoutError):
        return HttpResponse(status=503)
    response = JsonResponse({"checkout": url})
    response["Cache-Control"] = "no-store"
    return response


def valid_signature(request):
    parts = request.headers.get("Paddle-Signature", "").split(";")
    ts = next((p[3:] for p in parts if p.startswith("ts=")), "")
    if not re.fullmatch("[0-9]{10}", ts) or abs(time.time() - int(ts)) > 5:
        return False
    digest = hmac.new(os.environ["PADDLE_SANDBOX_SECRET"].encode(), ts.encode() + b":" + request.body,
                      hashlib.sha256).hexdigest()
    return any(hmac.compare_digest(p.encode(), ("h1=" + digest).encode()) for p in parts)


def apply_payment(tx):
    if (tx["status"] != "completed" or tx["currency_code"] != "EUR" or not tx["subscription_id"]
            or tx["collection_mode"] != "automatic" or len(tx["items"]) != 1):
        raise ValueError
    terms = signing.loads(tx["custom_data"]["kartela"], salt="paddle-sandbox")
    item = tx["items"][0]
    price = item["price"]
    if (item["quantity"] != 1 or price["id"] != terms[3]
            or price["billing_cycle"] != {"interval": "month", "frequency": 1}
            or int(tx["details"]["totals"]["grand_total"]) != terms[4]
            or not any(p["status"] == "captured" and int(p["amount"]) == terms[4] for p in tx["payments"])):
        raise ValueError
    period = tx["billing_period"]
    start, end = (datetime.fromisoformat(period[key]) for key in ("starts_at", "ends_at"))
    if not (start <= timezone.now() < end and timedelta(days=27) < end - start < timedelta(days=32)):
        raise ValueError
    until = timezone.localdate(end - timedelta(microseconds=1))
    with transaction.atomic():
        clinic = ManagedClinic.objects.select_for_update().get(pk=terms[0])
        if contract(clinic) != terms:
            raise ValueError
        current = control.fetch(clinic)
        if "error" in current:
            raise control.ControlError("Offline")
        if (current["installation_id"] != clinic.installation_id or not current["applied"]
                or current["free_pilot"] is not False):
            raise ValueError
        if current["paid_until"] and current["paid_until"] >= until:
            return
        if control.push_paid_until(clinic, until) != until:
            raise control.ControlError("Pending confirmation")


@login_not_required
@csrf_exempt
@require_POST
def webhook(request):
    if not configured():
        raise Http404
    if not valid_signature(request):
        return HttpResponse(status=403)
    try:
        event = json.loads(request.body)
        if event["event_type"] != "transaction.completed":
            return HttpResponse(status=200)
        txn = event["data"]["id"]
        if not re.fullmatch("txn_[a-z0-9]{26}", txn):
            raise ValueError
        tx = api("transactions/" + txn)
        if tx["id"] != txn:
            raise ValueError
        apply_payment(tx)
    except (control.ControlError, URLError, TimeoutError):
        return HttpResponse(status=503)
    except (ValueError, KeyError, TypeError, IndexError, signing.BadSignature, ManagedClinic.DoesNotExist):
        return HttpResponse(status=400)
    return HttpResponse(status=200)
