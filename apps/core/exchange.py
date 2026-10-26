"""The EUR→ALL rate, read automatically from the Bank of Albania's official daily rate (docs/DATA.md).

The bank publishes one rate per working day, around midday, on its public page. Illyria Exchange and other
exchange offices have no page or feed that can be read (illyriaexchange.com is an empty placeholder), and their
counter rates differ by office and by hour, so the official rate is the one an accountant would use.
A rate typed in Settings still works and applies until the bank publishes its next one.
"""

import re
import urllib.request
from datetime import datetime
from decimal import Decimal, InvalidOperation

from django.utils import timezone

from .models import ExchangeRate

URL = "https://www.bankofalbania.org/Markets/Official_exchange_rate/"
SOURCE = "Bank of Albania"
_EUR = re.compile(r"<td[^>]*>\s*EUR\s*</td>\s*<td[^>]*>\s*([0-9]+[.,][0-9]+)\s*</td>", re.I)
_DATE = re.compile(r"Last update:.*?(\d{2}\.\d{2}\.\d{4})", re.S)


class RateError(Exception):
    pass


def parse(html):
    """(lek per euro, date published) from the bank's page."""
    rate, day = _EUR.search(html), _DATE.search(html)
    if not rate or not day:
        raise RateError("The Bank of Albania page has changed: the euro rate was not found.")
    try:
        value = Decimal(rate.group(1).replace(",", "."))
    except InvalidOperation as exc:
        raise RateError(f"Unreadable rate: {rate.group(1)}") from exc
    if not Decimal("50") < value < Decimal("300"):  # a sanity check against reading the wrong number
        raise RateError(f"Unlikely rate: {value}")
    return value, datetime.strptime(day.group(1), "%d.%m.%Y").date()


def fetch():
    request = urllib.request.Request(URL, headers={"User-Agent": "Mozilla/5.0 (DentalCRM exchange rate)"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return parse(response.read().decode("utf-8", "ignore"))


def update(fetcher=fetch):
    """Save the bank's rate as a new row when it published one we don't have yet. Returns the new row or None."""
    value, day = fetcher()
    note = f"{SOURCE}, {day:%d.%m.%Y}"
    if ExchangeRate.objects.filter(note=note).exists():
        return None
    return ExchangeRate.objects.create(all_per_eur=value, effective_from=timezone.now(), note=note)
