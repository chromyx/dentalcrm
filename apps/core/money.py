from django.db import models


class Currency(models.TextChoices):
    """EUR is the reporting currency; ALL (Albanian lek) is also supported (spec §10, §13)."""

    EUR = "EUR", "EUR (€)"
    ALL = "ALL", "ALL (lek)"


REPORTING_CURRENCY = Currency.EUR
