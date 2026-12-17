"""F1b and Codex's review of P2f/F1a (13 Dec 2026): a close never misses a concurrent payment, the same press saved
once even when two retries race, look-alike payments serialized per patient, used credit no longer "unmatched",
older overpayments spendable once, support-only corrections and service refunds, posted payments read-only at the
clinic, the payment page's preview, per-currency header (G3), visits:edit (G8). Synthetic data, fixed dates; the
concurrency tests use real connections and wait at a barrier BEFORE entering the code under test."""

import threading
import time
from datetime import date
from decimal import Decimal
from io import StringIO

import pytest
from django.core.exceptions import ValidationError
from django.core.management import CommandError, call_command
from django.db import connection, transaction
from django.urls import reverse
from django.utils import timezone

from apps.core.models import ExchangeRate
from apps.finance import ledger, reconcile, services
from apps.finance.models import DayClose, Payment
from apps.finance.tests.payment_page import check_and_save, hidden
from apps.people.models import Person
from apps.visits.models import Visit, VisitItem

pytestmark = pytest.mark.django_db
D = Decimal
DAY, NEXT = date(2026, 3, 10), date(2026, 3, 11)


@pytest.fixture
def arta():
    ExchangeRate.objects.create(all_per_eur=D("100"))
    return Person.objects.create(first_name="Arta", last_name="Sintetike")


@pytest.fixture
def owner(django_user_model):
    return django_user_model.objects.create_superuser("owner", password="x" * 12)


def visit(person, price, currency="EUR", pricing=Visit.Pricing.CONFIRMED):
    v = Visit.objects.create(person=person, status=Visit.Status.DONE, date=DAY, pricing=pricing, currency=currency)
    VisitItem.objects.create(visit=v, name="Trajtim", unit_price=price)
    return v


def run_together(*jobs):
    """Each job in its own thread and connection, all released at once; returns results (or exceptions) in order."""
    barrier, out = threading.Barrier(len(jobs)), [None] * len(jobs)

    def run(i, job):
        try:
            barrier.wait(5)
            out[i] = job()
        except Exception as exc:  # noqa: BLE001 (returned to the test)
            out[i] = exc
        finally:
            connection.close()

    threads = [threading.Thread(target=run, args=(i, job)) for i, job in enumerate(jobs)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(20)
    return out


def slow_preview(monkeypatch):
    """Widen the window between "checked" and "saved", so an unserialized second desk would slip through."""
    original = ledger.preview

    def slow(*args, **kwargs):
        plan = original(*args, **kwargs)
        time.sleep(0.4)
        return plan

    monkeypatch.setattr(ledger, "preview", slow)


# ---------- Codex's review findings ----------

@pytest.mark.django_db(transaction=True)
def test_a_close_waits_for_a_payment_being_saved_and_counts_it(arta, owner):
    saved, release = threading.Event(), threading.Event()

    def desk():
        with transaction.atomic():
            ledger.post(arta, D("50"), "EUR", date=DAY)
            saved.set()
            release.wait(5)  # still not committed while the close starts

    def close():
        saved.wait(5)
        return ledger.close_day(DAY, {"EUR": D("50")}, user=owner)

    def let_go():
        saved.wait(5)
        time.sleep(0.4)  # the close is now waiting for the day's lock
        release.set()

    _, record, _ = run_together(desk, close, let_go)
    assert not isinstance(record, Exception), record
    assert record.totals["EUR"]["cash_in"] == "50.00"


@pytest.mark.django_db(transaction=True)
def test_a_payment_racing_a_close_is_refused_not_lost(arta, owner, monkeypatch):
    counting, release = threading.Event(), threading.Event()
    original = ledger.day_totals

    def paused(day):
        rows = original(day)
        counting.set()
        release.wait(5)
        return rows

    monkeypatch.setattr(ledger, "day_totals", paused)

    def desk():
        counting.wait(5)  # the close has counted the day and holds its lock
        return ledger.post(arta, D("50"), "EUR", date=DAY)

    def let_go():
        counting.wait(5)
        time.sleep(0.4)
        release.set()

    record, refused, _ = run_together(lambda: ledger.close_day(DAY, {"EUR": D("0")}, user=owner), desk, let_go)
    assert record.totals["EUR"]["cash_in"] == "0" and isinstance(refused, ValidationError)
    assert not Payment.objects.exists()


@pytest.mark.django_db(transaction=True)
def test_two_retries_of_the_same_press_get_the_same_payment(arta, monkeypatch):
    v = visit(arta, D("100"))
    slow_preview(monkeypatch)
    press = lambda: ledger.post(arta, D("50"), "EUR", visit=v, date=DAY, request_key="one").pk  # noqa: E731
    a, b = run_together(press, press)
    assert a == b and Payment.objects.count() == 1


@pytest.mark.django_db(transaction=True)
def test_two_desks_with_the_same_amount_get_the_warning(arta, monkeypatch):
    slow_preview(monkeypatch)
    a, b = run_together(lambda: ledger.post(arta, D("50"), "EUR", date=DAY, request_key="d1"),
                        lambda: ledger.post(arta, D("50"), "EUR", date=DAY, request_key="d2"))
    assert sum(isinstance(r, ledger.Duplicate) for r in (a, b)) == 1 and Payment.objects.count() == 1


def test_fully_used_credit_is_not_reported_as_unmatched(arta):
    ledger.post(arta, D("50"), "EUR", date=DAY)
    ledger.use_credit(arta, visit(arta, D("50")))
    assert not reconcile.report()["patients"]
    ledger.post(arta, D("80"), "EUR", date=DAY)  # unused credit is still listed, only its unused part
    ledger.use_credit(arta, visit(arta, D("30")))
    assert reconcile.report()["patients"][0]["outside"][0]["amount"] == D("50")


def test_an_older_overpayment_is_spendable_once(arta):
    old = visit(arta, D("100"))
    Payment.objects.create(person=arta, visit=old, amount=D("120"), currency="EUR", date=DAY)  # before F1
    assert ledger.credit(arta) == {"EUR": D("20")}
    made = ledger.use_credit(arta, visit(arta, D("20")))
    assert [(u.amount, u.applied_amount) for u in made] == [(D("20"), D("20"))]
    assert ledger.credit(arta) == {} and ledger.use_credit(arta, visit(arta, D("20"))) == []
    assert services.visit_money(old)["status"] == "paid"  # the original row is unchanged


# ---------- F1b: support corrections (S6) ----------

def test_support_corrects_a_typo_after_the_close_without_touching_the_closed_day(arta, owner):
    v = visit(arta, D("60000"), "ALL")
    typo = ledger.post(arta, D("50000"), "ALL", visit=v, date=DAY)
    closed = ledger.close_day(DAY, {"ALL": D("5000")}, user=owner, note="typed 50 000, received 5 000")
    with pytest.raises(ValidationError):
        ledger.correct(typo, reason="typo", by="")  # who approved it is required
    reversal, new = ledger.correct(typo, reason="typo", by="Bergi, request 1", amount=D("5000"), date=NEXT)
    assert (reversal.kind, reversal.corrects, new.corrects, new.amount) == ("reversal", typo, typo, D("5000"))
    assert reversal.amount_eur == typo.amount_eur  # the original's euro value, not today's rate
    assert services.visit_money(v)["remaining"] == D("55000")
    assert DayClose.objects.get().totals == closed.totals
    assert ledger.day_totals(NEXT)["ALL"]["corrections"] == D("-45000")  # shown apart, no cash moved
    assert ledger.day_totals(NEXT)["ALL"]["cash_in"] == 0
    with pytest.raises(ValidationError):
        ledger.correct(typo, reason="again", by="Bergi", date=NEXT)  # once
    typo.refresh_from_db()
    assert typo.amount == D("50000")  # the original row never changes


def test_a_same_day_reversal_takes_the_cash_back_out(arta):
    cash = ledger.post(arta, D("200"), "EUR", date=DAY)
    ledger.correct(cash, reason="wrong patient", by="Bergi", date=DAY)
    assert ledger.day_totals(DAY)["EUR"]["cash_in"] == 0 and ledger.credit(arta) == {}


def test_a_payment_whose_credit_was_used_is_not_reversed(arta):
    deposit = ledger.post(arta, D("100"), "EUR", date=DAY)
    ledger.use_credit(arta, visit(arta, D("60")))
    with pytest.raises(ValidationError):
        ledger.correct(deposit, reason="x", by="Bergi", date=NEXT)


# ---------- F1b: refund of a service already done (S5) ----------

def test_a_goodwill_refund_reduces_the_price_and_recreates_no_debt(arta):
    v = visit(arta, D("500"))
    paid = ledger.post(arta, D("500"), "EUR", visit=v, date=DAY)
    with pytest.raises(ValidationError):
        ledger.refund_service(paid, D("100"), reason="", by="Bergi")
    refund = ledger.refund_service(paid, D("100"), reason="crown redone", by="Bergi, request 2", date=NEXT)
    assert (refund.kind, refund.refund_of, refund.visit) == ("refund", paid, v)
    assert services.visit_money(Visit.objects.get(pk=v.pk)) == {
        "status": "paid", "total": D("400.00"), "paid": D("400"), "remaining": D("0.00")}
    assert ledger.credit(arta) == {}
    with pytest.raises(ValidationError):
        ledger.refund_service(paid, D("401"), reason="again", by="Bergi", date=NEXT)  # capped at what is left
    assert ledger.day_totals(NEXT)["EUR"]["cash_out"] == D("100")


# ---------- F1b: the clinic's pages ----------

@pytest.fixture
def desk(client, django_user_model):
    client.force_login(django_user_model.objects.create_user("reception", password="x" * 12))
    return client


def test_the_payment_page_previews_then_saves_once_dated_today(desk, arta):
    v = visit(arta, D("600"))
    url = reverse("finance:payment_create", args=[arta.pk])
    data = {"amount": "700", "currency": "EUR", "method": "cash", "visit": v.pk, "date": "2026-01-01"}
    page = desk.post(url, data).content.decode()
    assert "Check before saving" in page and "€600.00" in page and "€100.00" in page and not Payment.objects.exists()
    saved = {**data, "request_key": hidden(page, "request_key"), "review": hidden(page, "review"), "confirm": "1"}
    for _ in range(2):  # a double press
        desk.post(url, saved)
    payment = Payment.objects.get()
    assert payment.date == timezone.localdate() and payment.applied_amount == D("600")  # never backdated
    again = desk.post(url, data).content.decode()  # the same amount again: a new check
    retry = {**data, "request_key": hidden(again, "request_key"), "review": hidden(again, "review"), "confirm": "1"}
    assert "a second payment" in desk.post(url, retry).content.decode() and Payment.objects.count() == 1
    desk.post(url, {**retry, "second": "1"})
    assert Payment.objects.count() == 2


def test_save_posts_only_the_reviewed_values(desk, arta):
    """Codex 13.12: checked €700 for a €600 visit, then the amount edited to €7,000 and Save pressed: nothing is
    posted, a fresh check shows the new values. A forged Save without a check posts nothing either."""
    v = visit(arta, D("600"))
    url = reverse("finance:payment_create", args=[arta.pk])
    data = {"amount": "700", "currency": "EUR", "method": "cash", "visit": v.pk}
    page = desk.post(url, data).content.decode()
    saved = {**data, "request_key": hidden(page, "request_key"), "review": hidden(page, "review"), "confirm": "1"}
    for changed in ({"amount": "7000"}, {"method": "card"}, {"visit": ""}, {"currency": "ALL"}, {"review": "forged"},
                    {"review": ""}, {"request_key": "another"}):
        fresh = desk.post(url, {**saved, **changed}).content.decode()
        assert not Payment.objects.exists() and "Something changed after the check" in fresh, changed
    assert "€7,000.00" in desk.post(url, {**saved, "amount": "7000"}).content.decode()  # the fresh check
    desk.post(url, saved)  # the reviewed values themselves still save
    assert Payment.objects.get().amount == D("700")


def test_save_refuses_when_the_allocation_changed_meanwhile(desk, arta):
    """Reviewed: €600 on the visit, €100 credit. Another desk pays the visit before Save: under the lock the same
    €700 would be all credit, so nothing is posted and a fresh check shows it."""
    v = visit(arta, D("600"))
    url = reverse("finance:payment_create", args=[arta.pk])
    data = {"amount": "700", "currency": "EUR", "method": "cash", "visit": v.pk}
    page = desk.post(url, data).content.decode()
    ledger.post(arta, D("600"), "EUR", visit=v, date=timezone.localdate())
    fresh = desk.post(url, {**data, "request_key": hidden(page, "request_key"), "review": hidden(page, "review"),
                            "confirm": "1"}).content.decode()
    assert Payment.objects.count() == 1 and "Something changed after the check" in fresh
    with pytest.raises(ledger.Changed):  # the ledger itself checks it under the locks
        ledger.post(arta, D("700"), "EUR", visit=v, date=DAY, confirm_duplicate=True,
                    expect={"amount": "700.00", "to_visit": "600.00", "from_payment": "700.00", "credit": "100.00",
                            "rate": None})


def test_another_currency_needs_the_rate_on_the_page(desk, arta):
    v = visit(arta, D("60000"), "ALL")
    url = reverse("finance:payment_create", args=[arta.pk])
    assert "never guessed" in desk.post(url, {"amount": "500", "currency": "EUR", "method": "cash", "visit": v.pk}
                                        ).content.decode()
    check_and_save(desk, arta, {"amount": "500", "currency": "EUR", "method": "cash", "visit": v.pk, "rate": "100"})
    assert Payment.objects.get().applied_amount == D("50000")


def test_a_posted_payment_cannot_be_changed_or_archived_from_the_clinic(desk, arta):
    payment = ledger.post(arta, D("50"), "EUR", date=DAY)
    assert desk.post(reverse("finance:payment_edit", args=[payment.pk]), {"amount": "5"}).status_code == 403
    assert desk.post(reverse("finance:payment_archive", args=[payment.pk])).status_code == 403
    assert "Kartela support" in desk.get(reverse("finance:payment_edit", args=[payment.pk])).content.decode()
    payment.refresh_from_db()
    assert payment.amount == D("50") and not payment.is_archived


def test_marking_paid_goes_through_the_ledger(desk, arta):
    v = visit(arta, D("300"))
    later = Payment.objects.create(person=arta, visit=v, amount=D("400"), currency="EUR", date=DAY,
                                   status=Payment.Status.EXPECTED)
    desk.post(reverse("finance:payment_mark_paid", args=[later.pk]), {"method": "card"})
    later.refresh_from_db()
    assert (later.status, later.applied_amount, later.date) == ("paid", D("300"), timezone.localdate())
    assert ledger.credit(arta) == {"EUR": D("100")}


def test_the_header_and_money_tab_read_the_same_per_currency_balances(desk, arta):
    visit(arta, D("600"))
    visit(arta, D("10000"), "ALL")
    ledger.post(arta, D("100"), "EUR", date=DAY)
    detail = reverse("people:detail", args=[arta.pk])
    page = desk.get(detail, {"tab": "money"}).content.decode()
    assert "ALL 10,000" in page or "10.000" in page or "10,000" in page
    assert "€600.00" in page and "credit" in page.lower()


def test_visit_page_keeps_an_awaiting_visit_unpriced(client, django_user_model, arta):
    from apps.catalogue.models import Service

    client.force_login(django_user_model.objects.create_user("clinic", password="x" * 12, is_staff=True))
    service = Service.objects.filter(active=True).first()
    v = Visit.objects.create(person=arta, number=1, date=DAY, pricing=Visit.Pricing.AWAITING, currency="EUR")
    item = VisitItem.objects.create(visit=v, name="Trajtim")
    client.post(reverse("visits:edit", args=[v.pk]), {
        "v-number": 1, "v-status": "done", "v-date": "2026-03-10", "v-currency": "EUR", "v-discount": "0",
        "items-TOTAL_FORMS": 1, "items-INITIAL_FORMS": 1, "items-MIN_NUM_FORMS": 0, "items-MAX_NUM_FORMS": 1000,
        "items-0-id": item.pk, "items-0-name": item.name, "items-0-service": service.pk, "items-0-quantity": "1"})
    item.refresh_from_db()
    assert item.service == service and item.unit_price is None  # G8: no list price slipped in


def test_the_support_command_shows_first_and_saves_only_with_yes(arta):
    payment = ledger.post(arta, D("50"), "EUR", date=DAY)
    out = StringIO()
    call_command("finance_support", "correct", str(payment.pk), "--reason", "typo", "--by", "Bergi", stdout=out)
    assert "Nothing saved" in out.getvalue() and Payment.objects.count() == 1 and "Arta" not in out.getvalue()
    with pytest.raises(CommandError):
        call_command("finance_support", "correct", str(payment.pk), "--yes", stdout=out)  # no reason
    call_command("finance_support", "correct", str(payment.pk), "--reason", "typo", "--by", "Bergi", "--yes",
                 stdout=out)
    assert Payment.objects.filter(kind="reversal", corrects=payment).count() == 1
