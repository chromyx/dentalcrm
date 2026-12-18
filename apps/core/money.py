import re

from django import forms
from django.db import models

DOT_THOUSANDS = re.compile(r"\d{1,3}(\.\d{3})+(,\d{1,2})?")
COMMA_THOUSANDS = re.compile(r"\d{1,3}(,\d{3})+(\.\d{1,2})?")


def plain_amount(text):
    """An amount as people type it → what Decimal reads: "10.000" and "1.250.000,50" (Albanian), "10,000" → 10000…;
    "5,50" → 5.50. A dot or comma before groups of exactly three digits separates thousands, so "1.250" is 1250, never
    1.25 (it saved 1000 times too little before, 2026-12-18). Only for money: never an exchange rate."""
    text = (text or "").strip().replace(" ", "").replace("\u00a0", "")
    if DOT_THOUSANDS.fullmatch(text):
        text = text.replace(".", "")
    elif COMMA_THOUSANDS.fullmatch(text):
        text = text.replace(",", "")
    return text.replace(",", ".")


class AmountField(forms.DecimalField):
    """A money box that reads "10.000" as ten thousand (plain_amount)."""

    def to_python(self, value):
        return super().to_python(plain_amount(value) if isinstance(value, str) else value)


class Currency(models.TextChoices):
    """EUR is the reporting currency; ALL (Albanian lek) is also supported (spec §10, §13)."""

    EUR = "EUR", "EUR (€)"
    ALL = "ALL", "ALL (lek)"


class PaymentCurrency(models.TextChoices):
    """F1 (owner, 2026-12-13): money can be received in euros, lek or dollars. Prices, preventivi and visits stay in
    EUR or ALL; a dollar payment is credit, or counts on a visit only at a rate typed and confirmed at the desk."""

    EUR = "EUR", "EUR (€)"
    ALL = "ALL", "ALL (lek)"
    USD = "USD", "USD ($)"


REPORTING_CURRENCY = Currency.EUR
