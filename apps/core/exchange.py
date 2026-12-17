"""The EUR→ALL rate, read automatically from the Bank of Albania's official daily rate (docs/DATA.md).

The bank publishes one rate per working day, around midday, on its public page. The owner (2026-12-17) also wants
Iliria'98's counter rate: iliria98.com shows it, but behind a bot check that a server must not get around, so it is
typed in Settings. A rate typed as Iliria'98's stays (the daily job leaves it) until someone goes back to the bank.
"""

import re
import urllib.request
from datetime import datetime
from decimal import Decimal, InvalidOperation

from django.utils import timezone

from .models import ExchangeRate

URL = "https://www.bankofalbania.org/Markets/Official_exchange_rate/"
SOURCE = "Bank of Albania"
ILIRIA = "Iliria'98"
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


def from_iliria(rate=None):
    rate = rate or ExchangeRate.current()
    return bool(rate and rate.note.startswith(ILIRIA))


def update(fetcher=fetch, force=False):
    """Save the bank's rate as a new row when it published one we don't have yet. Returns the new row or None.
    While the clinic uses Iliria'98's typed rate nothing changes, unless force (Settings: back to the bank)."""
    if from_iliria() and not force:
        return None
    value, day = fetcher()
    note = f"{SOURCE}, {day:%d.%m.%Y}"
    if ExchangeRate.objects.filter(note=note).exists() and not (force and from_iliria()):
        return None
    return ExchangeRate.objects.create(all_per_eur=value, effective_from=timezone.now(), note=note)
