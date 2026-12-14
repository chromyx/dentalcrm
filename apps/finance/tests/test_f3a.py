"""F3a: what is owed, read only (F3a_acceptance.md). Doctor to doctor per direction and currency, gross both ways;
opening + movements − settlements = closing; clinic payments and other currencies never settle EUR; refunds and
reversals in their own period; production is never the clinic's debt; Owner only; nothing written. Synthetic only."""

from datetime import date
from decimal import Decimal

import pytest
from django.conf import settings
from django.urls import reverse

from apps.audit.models import AuditLog
from apps.finance import ledger, services
from apps.finance.models import DoctorPayout, Payment
from apps.finance.obligations import reconcile
from apps.finance.tests.test_f2b import APR, MAR, MAY, doc, work
from apps.finance.tests.test_ledger import arta  # noqa: F401  (fixture)
from apps.people.models import Person

pytestmark = pytest.mark.django_db
D = Decimal
ALL_TIME = (None, date(2026, 12, 31))


def patient(name, own_doctor, pct=10):
    """A synthetic patient whose own doctor is `own_doctor` (their first visit, unpaid, long before)."""
    p = Person.objects.create(first_name=name, last_name="Sintetik", referral_pct=D(pct))
    work(p, own_doctor, 10, day=date(2026, 1, 5))
    return p


def owed(result, a, b, cur="EUR"):
    return next((r for r in result["lines"] if (r["from"], r["to"], r["currency"]) == (a, b, cur)), None)


def numbers(r):
    return r and (r["opening"], r["moves"], r["settled"], r["closing"])


@pytest.fixture
def pair(arta):
    a, b = doc("Sint A"), doc("Sint B")
    p = patient("Pa", b)  # B's patient: A works on them → A owes B 10%
    q = patient("Qa", a)  # A's patient: B works on them → B owes A 10%
    ledger.post(p, D(1000), "EUR", visit=work(p, a, 1000), date=date(2026, 3, 10))
    ledger.post(q, D(400), "EUR", visit=work(q, b, 400), date=date(2026, 3, 12))
    return a, b, p, q


def test_both_directions_stay_gross_and_the_net_is_information_only(pair):
    a, b, _p, _q = pair
    DoctorPayout.objects.create(from_doctor=a, to_doctor=b, amount=D(30), currency="EUR", date=date(2026, 3, 20))
    DoctorPayout.objects.create(to_doctor=b, amount=D(500), currency="EUR", date=date(2026, 3, 21))  # the clinic paid
    DoctorPayout.objects.create(from_doctor=a, to_doctor=b, amount=D(5000), currency="ALL", date=date(2026, 3, 22))
    r = reconcile(*MAR)
    assert numbers(owed(r, a, b)) == (0, 100, 30, 70)
    assert numbers(owed(r, b, a)) == (0, 40, 0, 40)
    assert [(n["a_to_b"], n["b_to_a"], n["net"]) for n in r["nets"]] == [(D(70), D(40), D(30))]
    lek = owed(r, a, b, "ALL")
    assert numbers(lek) == (0, 0, 5000, -5000) and lek["unmatched"]  # never reduces the EUR line, highlighted
    assert any("ALL" in f for f in r["review"])
    # the same closing as Finances → Doctors, which nets the pair
    assert [(o["from"], o["to"], o["amount"]) for o in services.doctors_money()["owing"] if o["currency"] == "EUR"] \
        == [(a, b, D(30))]


def test_a_march_debt_paid_partly_in_april_keeps_march(pair):
    a, b, _p, _q = pair
    march = numbers(owed(reconcile(*MAR), a, b))
    DoctorPayout.objects.create(from_doctor=a, to_doctor=b, amount=D(60), currency="EUR", date=date(2026, 4, 3))
    assert numbers(owed(reconcile(*MAR), a, b)) == march == (0, 100, 0, 100)
    assert numbers(owed(reconcile(*APR), a, b)) == (100, 0, 60, 40)
    assert numbers(owed(reconcile(*ALL_TIME), a, b)) == (0, 100, 60, 40)
    DoctorPayout.objects.create(from_doctor=a, to_doctor=b, amount=D(70), currency="EUR", date=date(2026, 5, 2))
    may = owed(reconcile(*MAY), a, b)
    assert numbers(may) == (40, 0, 70, -30) and may["excess"]  # more than owed: highlighted, nothing offset


def test_archived_payouts_never_count_and_each_one_counts_once(pair):
    a, b, _p, _q = pair
    x = DoctorPayout.objects.create(from_doctor=a, to_doctor=b, amount=D(30), currency="EUR", date=date(2026, 3, 31))
    DoctorPayout.objects.create(from_doctor=a, to_doctor=b, amount=D(20), currency="EUR", date=date(2026, 4, 1))
    assert sum(owed(reconcile(*p), a, b)["settled"] for p in (MAR, APR)) == owed(reconcile(*ALL_TIME), a, b)["settled"] == 50
    x.archive()
    assert numbers(owed(reconcile(*MAR), a, b)) == (0, 100, 0, 100)


def test_refunds_and_reversals_move_only_their_own_period(arta):
    a, b = doc("Sint A"), doc("Sint B")
    p = patient("Pa", b)
    v = work(p, a, 1000)
    first = ledger.post(p, D(600), "EUR", visit=v, date=date(2026, 3, 10))
    last = ledger.post(p, D(400), "EUR", visit=v, date=date(2026, 3, 20))
    ledger.refund_service(first, D(200), reason="synthetic", by="owner", date=date(2026, 4, 2))
    ledger.correct(last, reason="synthetic", by="owner", date=date(2026, 5, 4))
    assert numbers(owed(reconcile(*MAR), a, b)) == (0, 100, 0, 100)
    assert numbers(owed(reconcile(*APR), a, b)) == (100, -20, 0, 80)
    assert numbers(owed(reconcile(*MAY), a, b)) == (80, -40, 0, 40)
    assert [s["amount"] for s in owed(reconcile(*ALL_TIME), a, b)["sources"]] == [60, 40, -20, -40]


def test_production_is_never_the_clinics_debt_and_patients_stay_apart(pair):
    a, b, p, _q = pair
    DoctorPayout.objects.create(to_doctor=a, amount=D(250), currency="EUR", date=date(2026, 3, 25))
    r = reconcile(*MAR)
    row = next(c for c in r["clinic"] if c["doctor"] == a)
    assert (row["production"], row["paid"]) == (D(1000), D(250))
    assert "debt" not in row and any("not the clinic's debt" in f for f in r["review"])
    assert numbers(owed(r, a, b)) == (0, 100, 0, 100)  # the clinic's payment settles nothing between doctors
    assert dict(r["patients"]["currencies"])["EUR"]["remaining"] == D(20)  # the two unpaid first visits


def test_an_unclear_own_doctor_is_listed_to_review(arta):
    a, b = doc("Sint A"), doc("Sint B")
    p = Person.objects.create(first_name="Pa", last_name="Sintetik", referral_pct=D(10))
    work(p, a, 10, day=date(2026, 1, 5))
    work(p, b, 10, day=date(2026, 1, 5))
    ledger.post(p, D(500), "EUR", visit=work(p, b, 500), date=date(2026, 3, 10))
    assert any("not clear" in f and "Pa" in f for f in reconcile(*MAR)["review"])


def test_owner_only_read_only_and_in_three_languages(client, django_user_model, pair):
    a, b, _p, _q = pair
    url = reverse("finance:obligations") + "?period=all"
    client.force_login(django_user_model.objects.create_user("admin", password="x" * 12, is_staff=True))
    assert client.get(url).status_code == 404
    client.force_login(django_user_model.objects.create_user("staff", password="x" * 12))
    assert client.get(url).status_code == 404
    client.force_login(django_user_model.objects.create_superuser("owner", password="x" * 12))
    before = (Payment.objects.count(), DoctorPayout.all_objects.count(), AuditLog.objects.count())
    for lang, title in (("en", "What is owed"), ("it", "Cosa è dovuto"), ("sq", "Çfarë detyrohet")):
        client.cookies[settings.LANGUAGE_COOKIE_NAME] = lang
        page = client.get(url)
        assert page.status_code == 200 and title in page.content.decode()
        assert a.name in page.content.decode() and b.name in page.content.decode()
    assert (Payment.objects.count(), DoctorPayout.all_objects.count(), AuditLog.objects.count()) == before


# ---------- Codex's F3a recheck (F3a_recheck_F3b.md) ----------

@pytest.fixture(autouse=True)
def english():
    """Review notes are read in English (a page request earlier in the run leaves its language active)."""
    from django.utils import translation

    with translation.override("en"):
        yield

def test_a_full_refund_or_reversal_without_any_payout_claims_no_payment(arta):
    a, b = doc("Sint A"), doc("Sint B")
    p = patient("Pa", b)
    refunded = ledger.post(p, D(1000), "EUR", visit=work(p, a, 1000), date=date(2026, 3, 10))
    ledger.refund_service(refunded, D(1000), reason="synthetic", by="owner", date=date(2026, 4, 2))
    reversed_ = ledger.post(p, D(1000), "USD", visit=work(p, a, 1000, "USD"), date=date(2026, 3, 10))
    ledger.correct(reversed_, reason="synthetic", by="owner", date=date(2026, 4, 3))
    r = reconcile(*APR)
    for cur in ("EUR", "USD"):
        row = owed(r, a, b, cur)
        assert numbers(row) == (100, -100, 0, 0) and not row["unmatched"] and not row["excess"]
    assert not any("paid" in f for f in r["review"]), r["review"]  # the opening is an accrual, not a payment


def test_an_older_unmatched_payout_stays_flagged_and_a_refund_after_a_payout_is_an_excess(arta):
    a, b, c = doc("Sint A"), doc("Sint B"), doc("Sint C")
    DoctorPayout.objects.create(from_doctor=c, to_doctor=a, amount=D(25), currency="EUR", date=date(2026, 3, 5))
    p = patient("Pa", b)
    paid = ledger.post(p, D(1000), "EUR", visit=work(p, a, 1000), date=date(2026, 3, 10))
    DoctorPayout.objects.create(from_doctor=a, to_doctor=b, amount=D(100), currency="EUR", date=date(2026, 3, 20))
    ledger.refund_service(paid, D(1000), reason="synthetic", by="owner", date=date(2026, 4, 2))
    r = reconcile(*APR)
    older = owed(r, c, a)
    assert numbers(older) == (-25, 0, 0, -25) and older["unmatched"]  # paid in March, nothing ever owed that way
    after = owed(r, a, b)
    assert numbers(after) == (0, -100, 0, -100) and after["excess"] and not after["unmatched"]
    assert any("more than is owed" in f and a.name in f for f in r["review"])


def test_the_number_of_queries_does_not_grow_with_visits_payments_or_unclear_owners(arta):
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    a, b = doc("Sint A"), doc("Sint B")

    def add(n):
        for _ in range(n):
            p = Person.objects.create(first_name=f"Pa{Person.objects.count()}", last_name="Sintetik", referral_pct=D(10))
            work(p, a, 10, day=date(2026, 1, 5))
            work(p, b, 10, day=date(2026, 1, 5))  # two doctors on the first day: listed to review
            v = work(p, a, 200)
            x = ledger.post(p, D(150), "EUR", visit=v, date=date(2026, 3, 10))
            x.applied_amount = None  # an older row from before F1, without frozen amounts
            x.save()
            ledger.post(p, D(10), "EUR", visit=work(p, b, 10, day=date(2026, 3, 11)), date=date(2026, 3, 11))
            v.status = v.Status.DONE
            v.save()

    def count():
        with CaptureQueriesContext(connection) as q:
            result = reconcile(*MAR)
        return len(q), result

    add(1)
    count()
    first, small = count()
    add(20)
    last, big = count()
    assert last <= first + 2, (first, last)
    assert sum(1 for f in big["review"] if "not clear" in f) == 21
    assert dict(big["patients"]["currencies"])["EUR"]["remaining"] > 0
