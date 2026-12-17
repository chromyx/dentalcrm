from datetime import date
from decimal import Decimal

import pytest
from django.contrib.auth.models import Permission
from django.core.exceptions import ValidationError
from django.urls import reverse

from apps.finance import ledger
from apps.finance.models import DayClose, closed_days
from apps.people.models import Person

pytestmark = pytest.mark.django_db


def test_month_close(client, django_user_model):
    user = django_user_model.objects.create_user("accountant")
    client.force_login(user)
    url = reverse("finance:month_close") + "?month=2025-02"
    assert client.get(url).status_code == 403
    user.user_permissions.add(Permission.objects.get(codename="add_dayclose"))
    assert client.get(url).status_code == 200
    patient = Person.objects.create(first_name="Sample")
    first, last = date(2025, 2, 1), date(2025, 2, 28)
    for day, amount in [(first, 10), (last, 25)]:
        ledger.post(patient, Decimal(amount), "EUR", date=day)
    assert client.post(url, {"counted_EUR":"0"}).status_code == 200
    assert not DayClose.objects.exists()
    assert client.post(url, {"counted_EUR":"35"}).status_code == 302
    close = DayClose.objects.get()
    assert close.period_start == first and close.day == last
    assert Decimal(close.totals["EUR"]["cash_in"]) == 35
    assert closed_days({first, last, date(2025, 3, 1)}) == {first,last}
    with pytest.raises(ValidationError):
        ledger.close_day(last, {}, user=user, monthly=True)
    assert ledger.opening(date(2025,3,1))["EUR"] == 35
    assert client.get(url).status_code == 200
    assert client.post(reverse("finance:month_close")+"?month=2099-01", {"counted_EUR":"35"}).status_code == 200
    assert DayClose.objects.count() == 1

