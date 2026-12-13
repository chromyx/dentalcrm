from django.db import models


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
