"""Amounts typed the Albanian way (2026-12-18): "10.000" was saved as 10."""

import pytest

from apps.core.money import plain_amount


@pytest.mark.parametrize("typed, read", [
    ("10.000", "10000"), ("1.250.000", "1250000"), ("1.250.000,50", "1250000.50"), ("10,000", "10000"),
    ("5 000", "5000"), ("5,50", "5.50"), ("5.5", "5.5"), ("2750", "2750"), ("0,99", "0.99"), ("", ""),
    ("12.34", "12.34"), ("1234.567", "1234.567"),  # not thousands groups: left for the 2-decimals check to refuse
])
def test_plain_amount(typed, read):
    assert plain_amount(typed) == read
