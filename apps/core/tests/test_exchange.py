"""The EUR→ALL rate comes from the Bank of Albania by itself."""

from datetime import date
from decimal import Decimal

import pytest
from django.urls import reverse

from apps.core import exchange
from apps.core.models import ExchangeRate

pytestmark = pytest.mark.django_db

PAGE = """<div class="mb-2"><span class="font-weight-normal">Last update:</span>&nbsp;<span><b>23.10.2026</b>&nbsp;<em><b>12:16:19</b></em></span></div>
<TABLE><TR> <TD nowrap>US Dollar</TD> <TD nowrap>USD</TD> <td align="right" nowrap>83.12</td> </TR>
<TR> <TD nowrap>Euro</TD> <TD nowrap>EUR</TD> <td align="right" nowrap>90.74</td> <td align="right" nowrap>+0.10</td> </TR></TABLE>"""


def test_reads_the_euro_row_and_the_date():
    assert exchange.parse(PAGE) == (Decimal("90.74"), date(2026, 10, 23))


def test_a_changed_page_is_reported_not_guessed():
    with pytest.raises(exchange.RateError):
        exchange.parse("<html>nothing here</html>")


def test_saves_each_published_rate_once():
    fetch = lambda: exchange.parse(PAGE)  # noqa: E731
    row = exchange.update(fetch)
    assert row.all_per_eur == Decimal("90.74") and row.note == "Bank of Albania, 23.10.2026"
    assert exchange.update(fetch) is None and ExchangeRate.objects.count() == 1
    assert ExchangeRate.current() == row


def test_a_rate_typed_from_iliria_stays_until_the_bank_is_chosen_again(admin_client):
    """Owner, 2026-12-17: Iliria'98's counter rate is typed (their page has a bot check); the daily job leaves it."""
    fetch = lambda: exchange.parse(PAGE)  # noqa: E731
    admin_client.post(reverse("core:settings"), {"section": "rate", "all_per_eur": "89"})
    typed = ExchangeRate.current()
    assert typed.all_per_eur == Decimal("89") and typed.note.startswith("Iliria'98") and exchange.from_iliria()
    assert exchange.update(fetch) is None and ExchangeRate.current() == typed  # the job changes nothing
    back = exchange.update(fetch, force=True)  # Settings → Use the Bank of Albania again
    assert back.note == "Bank of Albania, 23.10.2026" and ExchangeRate.current() == back and not exchange.from_iliria()
