"""F3b: a doctor reports paying another doctor; the receiver or the Owner confirms it once (F3a_recheck_F3b.md).
Pending changes nothing; one confirmation makes exactly one DoctorPayout; no self-confirmation; amounts, conflicts,
retries and concurrency; terms kept at report and confirmation; old routes closed. Synthetic only."""

import threading
import time
from datetime import date
from decimal import Decimal

import pytest
from django.conf import settings
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import connection, transaction
from django.urls import reverse
from django.utils import translation

from apps.audit.models import AuditLog
from apps.finance import ledger
from apps.finance import obligations as f3
from apps.finance.forms import DoctorPayoutForm
from apps.finance.models import DoctorPaymentReport, DoctorPayout
from apps.finance.tests.test_f2b import doc, work
from apps.finance.tests.test_f3a import patient
from apps.finance.tests.test_ledger import arta  # noqa: F401  (fixture)
from apps.people.models import Person

pytestmark = pytest.mark.django_db
D = Decimal
KEY = "0" * 32 + "-1"  # the shape of the page key my_money gives each form
Status = DoctorPaymentReport.Status


@pytest.fixture(autouse=True)
def english():
    with translation.override("en"):
        yield


def line(doctor, other, cur="EUR", out=True):
    return next((r for r in f3.doctor_lines(doctor) if (r["other"], r["currency"], r["out"]) == (other, cur, out)), None)


def view(doctor, other, cur="EUR", out=True):
    r = line(doctor, other, cur, out)
    return r and (r["due"], r["pending"])


@pytest.fixture
def owes(arta, django_user_model):
    """A owes B €100: B's patient paid €1,000 for A's work, 10% to the patient's own doctor."""
    a, b = doc("Sint A"), doc("Sint B")
    p = patient("Zelinda", b)
    pay = ledger.post(p, D(1000), "EUR", visit=work(p, a, 1000), date=date(2026, 3, 10))
    reception = django_user_model.objects.create_user("reception", password="x" * 12)
    owner = django_user_model.objects.create_superuser("owner", password="x" * 12)
    return a, b, p, pay, reception, owner


def test_a_partial_report_changes_nothing_until_one_confirmation(owes):
    a, b, _p, _pay, reception, _owner = owes
    rep = f3.report(a, b.pk, "EUR", D(30), reception)
    assert rep.status == Status.PENDING and rep.due_at_report == 100 and rep.terms
    assert view(a, b) == view(b, a, out=False) == (D(100), D(30))  # both sides: €100 due, €30 pending
    assert not DoctorPayout.objects.exists()
    f3.confirm(rep.pk, reception, b)
    f3.confirm(rep.pk, reception, b)  # a retry: the same confirmation, nothing more
    rep.refresh_from_db()
    payout = DoctorPayout.objects.get()
    assert (rep.status, rep.payout, rep.decided_as, payout.amount, payout.from_doctor, payout.to_doctor) == \
        (Status.CONFIRMED, payout, "recipient", D(30), a, b)
    assert rep.confirmed_terms == rep.terms
    assert view(a, b) == view(b, a, out=False) == (D(70), D(0))
    assert AuditLog.objects.filter(object_id=str(rep.pk), content_type__model="doctorpaymentreport").count() >= 2  # who reported and who confirmed, and when


def test_empty_amount_reports_all_that_is_open(owes):
    a, b, _p, _pay, reception, _owner = owes
    f3.report(a, b.pk, "EUR", D(30), reception)
    assert f3.report(a, b.pk, "EUR", None, reception).amount == D(70)
    with pytest.raises(ValidationError):
        f3.report(a, b.pk, "EUR", D("0.01"), reception)  # all of it is pending already


def test_nobody_confirms_their_own_payment(owes, django_user_model):
    a, b, _p, _pay, reception, owner = owes
    c = doc("Sint C")
    rep = f3.report(a, b.pk, "EUR", D(30), reception)
    for who, as_doctor in ((reception, a), (reception, c), (django_user_model.objects.create_user("admin", password="x" * 12,
                                                                                                   is_staff=True), None)):
        with pytest.raises(PermissionDenied):
            f3.confirm(rep.pk, who, as_doctor)
    with pytest.raises(PermissionDenied):
        f3.close(rep.pk, reception, b, withdraw=True)  # only the payer withdraws
    own = f3.report(a, b.pk, "EUR", D(20), owner)  # the Owner typed A's code and reported: not theirs to confirm
    with pytest.raises(PermissionDenied):
        f3.confirm(own.pk, owner, None)
    a.user = owner
    a.save()
    with pytest.raises(PermissionDenied):
        f3.confirm(rep.pk, owner, None)  # the Owner is the paying doctor
    a.user = None
    a.save()
    assert f3.confirm(rep.pk, owner, None).decided_as == "owner"
    assert DoctorPayout.objects.count() == 1


@pytest.mark.parametrize("amount", [D(0), D(-5), D("10.005"), D("NaN"), D("100.01")])
def test_invalid_amounts_are_refused(owes, amount):
    a, b, _p, _pay, reception, _owner = owes
    with pytest.raises(ValidationError):
        f3.report(a, b.pk, "EUR", amount, reception)
    assert not DoctorPaymentReport.objects.exists()


def test_only_an_existing_outgoing_line_can_be_reported(owes):
    a, b, _p, _pay, reception, _owner = owes
    for doctor, to, cur in ((b, a.pk, "EUR"), (a, b.pk, "ALL"), (a, b.pk, "USD"), (a, doc("Sint C").pk, "EUR")):
        with pytest.raises(ValidationError):
            f3.report(doctor, to, cur, D(10), reception)


def test_currencies_stay_apart_and_lek_is_whole(arta):
    a, b = doc("Sint A"), doc("Sint B")
    p = patient("Pa", b)
    for cur, price in (("EUR", 1000), ("ALL", 100000), ("USD", 500)):
        ledger.post(p, D(price), cur, visit=work(p, a, price, cur), date=date(2026, 3, 10))
    assert {r["currency"]: r["due"] for r in f3.doctor_lines(a)} == {"EUR": D(100), "ALL": D(10000), "USD": D(50)}
    with pytest.raises(ValidationError):
        f3.report(a, b.pk, "ALL", D("10.50"), None)
    f3.confirm(f3.report(a, b.pk, "ALL", D(4000), None).pk, None, b)
    assert {r["currency"]: r["due"] for r in f3.doctor_lines(a)} == {"EUR": D(100), "ALL": D(6000), "USD": D(50)}


def test_the_same_page_twice_makes_one_report(owes):
    a, b, _p, _pay, reception, _owner = owes
    first = f3.report(a, b.pk, "EUR", D(30), reception, "page-1")
    assert f3.report(a, b.pk, "EUR", D(30), reception, "page-1") == first
    with pytest.raises(ValidationError, match="Refresh"):
        f3.report(b, a.pk, "EUR", D(30), reception, "page-1")  # another doctor's key
    assert DoctorPaymentReport.objects.count() == 1


def test_a_refund_or_a_competing_payment_stops_an_excess_confirmation(owes):
    a, b, _p, pay, reception, _owner = owes
    first = f3.report(a, b.pk, "EUR", D(60), reception)
    second = f3.report(a, b.pk, "EUR", D(40), reception)
    ledger.refund_service(pay, D(300), reason="synthetic", by="owner", date=date(2026, 4, 2))  # due now €70
    f3.confirm(first.pk, reception, b)
    with pytest.raises(ValidationError):
        f3.confirm(second.pk, reception, b)  # €40 > €10 still owed
    assert DoctorPayout.objects.count() == 1 and view(a, b) == (D(10), D(40))


def test_changed_terms_are_never_settled_silently(owes):
    a, b, p, _pay, reception, _owner = owes
    rep = f3.report(a, b.pk, "EUR", D(30), reception)
    p.referral_pct = D(20)
    p.save()
    with pytest.raises(ValidationError):
        f3.confirm(rep.pk, reception, b)
    f3.close(rep.pk, reception, b, withdraw=False)  # rejected: no money moves
    rep.refresh_from_db()
    assert rep.status == Status.REJECTED and not DoctorPayout.objects.exists()
    with pytest.raises(ValidationError):
        f3.confirm(rep.pk, reception, b)


def test_an_unclear_own_doctor_cannot_be_reported(arta):
    a, b = doc("Sint A"), doc("Sint B")
    p = Person.objects.create(first_name="Pa", last_name="Sintetik", referral_pct=D(10))
    work(p, b, 10, day=date(2026, 1, 5))
    work(p, doc("Sint C"), 10, day=date(2026, 1, 5))
    ledger.post(p, D(1000), "EUR", visit=work(p, a, 1000), date=date(2026, 3, 10))
    assert line(a, b)["unclear"]
    with pytest.raises(ValidationError):
        f3.report(a, b.pk, "EUR", D(10), None)


def test_withdrawal_has_no_effect_and_a_legacy_payout_counts_once(owes):
    a, b, _p, _pay, reception, _owner = owes
    legacy = DoctorPayout.objects.create(from_doctor=a, to_doctor=b, amount=D(20), currency="EUR", date=date(2026, 3, 20))
    rep = f3.report(a, b.pk, "EUR", D(80), reception)
    f3.close(rep.pk, reception, a, withdraw=True)
    assert view(a, b) == (D(80), D(0))
    f3.confirm(f3.report(a, b.pk, "EUR", None, reception).pk, reception, b)
    assert view(a, b) is None  # nothing left either way
    assert DoctorPayout.objects.count() == 2 and DoctorPayout.objects.filter(pk=legacy.pk).exists()


def test_old_routes_cannot_bypass_a_confirmation(owes, client, django_user_model):
    a, b, _p, _pay, reception, _owner = owes
    form = DoctorPayoutForm({"date": "2026-04-01", "to_doctor": b.pk, "from_doctor": a.pk, "amount": "30",
                             "currency": "EUR"})
    assert not form.is_valid() and "from_doctor" in form.errors
    assert DoctorPayoutForm({"date": "2026-04-01", "to_doctor": b.pk, "amount": "30", "currency": "EUR"}).is_valid()
    payout = f3.confirm(f3.report(a, b.pk, "EUR", D(30), reception).pk, reception, b).payout
    client.force_login(django_user_model.objects.create_user("admin", password="x" * 12, is_staff=True))
    client.post(reverse("finance:doctors"), {"action": "archive", "pk": payout.pk})
    payout.refresh_from_db()
    assert not payout.is_archived
    payout.archive(support=True)  # support only, recorded in the history
    assert DoctorPayout.all_objects.get(pk=payout.pk).is_archived


def _unlock(client, user, doctor):
    client.force_login(user)
    session = client.session
    session["doctor_money"] = [doctor.pk, time.time() + 600]
    session.save()


def _form(client):
    """The fields of the "I paid this" form exactly as My money draws it (hidden key and signed open amount)."""
    import re

    page = client.get(reverse("finance:mine")).content.decode()
    form = next(f for f in re.findall(r"<form.*?</form>", page, re.S) if 'value="report"' in f)
    return dict(re.findall(r'name="([^"]+)" value="([^"]*)"', form))


def test_the_pages_enforce_who_acts_and_show_no_patient(owes, client, django_user_model):
    a, b, p, _pay, reception, owner = owes
    _unlock(client, reception, a)
    page = client.get(reverse("finance:mine")).content.decode()
    assert b.name in page and "100" in page and p.first_name not in page
    form = _form(client)
    client.post(reverse("finance:mine_payment"), dict(form, amount="30"))
    client.post(reverse("finance:mine_payment"), dict(form, amount="30"))  # a double press
    rep = DoctorPaymentReport.objects.get()
    assert client.post(reverse("finance:mine_payment"), {"action": "confirm", "pk": rep.pk}).status_code == 404
    _unlock(client, reception, doc("Sint C"))
    page = client.get(reverse("finance:mine")).content.decode()
    assert a.name not in page and b.name not in page  # another doctor's money stays hidden
    assert client.post(reverse("finance:mine_payment"), {"action": "reject", "pk": rep.pk}).status_code == 404
    session = client.session  # no code open any more
    del session["doctor_money"]
    session.save()
    assert client.post(reverse("finance:mine_payment"), {"action": "confirm", "pk": rep.pk}).status_code == 302
    _unlock(client, reception, b)
    for lang, words in (("en", "I received it"), ("it", "L'ho ricevuto"), ("sq", "E mora")):
        client.cookies[settings.LANGUAGE_COOKIE_NAME] = lang
        page = client.get(reverse("finance:mine")).content.decode()
        assert words in page and p.first_name not in page
    client.post(reverse("finance:mine_payment"), {"action": "confirm", "pk": rep.pk})
    assert DoctorPayout.objects.get().amount == D(30)
    client.force_login(django_user_model.objects.create_user("admin", password="x" * 12, is_staff=True))
    assert client.post(reverse("finance:obligations"), {"action": "confirm", "pk": rep.pk}).status_code == 404


def test_the_owner_confirms_on_what_is_owed(owes, client):
    a, b, _p, _pay, reception, owner = owes
    rep = f3.report(a, b.pk, "EUR", D(30), reception)
    client.force_login(owner)
    assert "Payments reported by doctors" in client.get(reverse("finance:obligations")).content.decode()
    client.post(reverse("finance:obligations"), {"action": "confirm", "pk": rep.pk})
    rep.refresh_from_db()
    assert rep.status == Status.CONFIRMED and rep.decided_by == owner and DoctorPayout.objects.count() == 1


# ---------- the real database, several requests at once ----------

def _at_once(*calls):
    results, start = [None] * len(calls), threading.Barrier(len(calls))

    def run(i, call):
        start.wait()
        try:
            results[i] = call()
        except Exception as e:  # noqa: BLE001 — the result is checked by the test
            results[i] = e
        finally:
            connection.close()

    threads = [threading.Thread(target=run, args=(i, c)) for i, c in enumerate(calls)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return results


@pytest.mark.django_db(transaction=True)
def test_confirmations_and_reports_at_the_same_moment(arta, django_user_model):
    with translation.override("en"):
        a, b = doc("Sint A"), doc("Sint B")
        p = patient("Pa", b)
        ledger.post(p, D(1000), "EUR", visit=work(p, a, 1000), date=date(2026, 3, 10))
        owner = django_user_model.objects.create_superuser("owner", password="x" * 12)
        rep = f3.report(a, b.pk, "EUR", D(30), None)
        both = _at_once(lambda: f3.confirm(rep.pk, owner, None), lambda: f3.confirm(rep.pk, None, b))
        assert DoctorPayout.objects.count() == 1 and DoctorPaymentReport.objects.get(pk=rep.pk).payout
        assert not any(isinstance(r, Exception) for r in both)  # the second one finds it confirmed
        races = _at_once(*[lambda k=k: f3.report(a, b.pk, "EUR", D(70), None, f"r{k}") for k in range(3)])
        assert sum(isinstance(r, DoctorPaymentReport) for r in races) == 1  # €70 open, reported once
        winner = next(r for r in races if isinstance(r, DoctorPaymentReport))
        f3.close(winner.pk, None, a, withdraw=True)
        same = _at_once(*[lambda: f3.report(a, b.pk, "EUR", D(10), None, "same") for _ in range(3)])
        assert DoctorPaymentReport.objects.filter(request_key="same").count() == 1  # a retry of one page
        assert all(isinstance(r, DoctorPaymentReport) for r in same) and len({r.pk for r in same}) == 1


# ---------- F3b_recheck.md: refund during confirmation, retries, changed input, the payer's own login ----------

def _probe_locked(person):
    """From another connection: True when the person's row is locked (a refund or payment would wait)."""
    from django.db import OperationalError

    out = []

    def probe():
        try:
            with transaction.atomic():
                list(Person._base_manager.select_for_update(nowait=True).filter(pk=person.pk))
            out.append(False)
        except OperationalError:
            out.append(True)
        finally:
            connection.close()

    t = threading.Thread(target=probe)
    t.start()
    t.join()
    return out[0]


def _on_read(monkeypatch, *calls):
    """Run calls[i] right after the i-th reading of the line inside confirm (the same hook as review_f3b_race.py)."""
    original, n = f3._line, [0]

    def hooked(*args, **kwargs):
        out = original(*args, **kwargs)
        if n[0] < len(calls):
            calls[n[0]]()
        n[0] += 1
        return out

    monkeypatch.setattr(f3, "_line", hooked)


def _in_thread(call):
    def run():
        try:
            call()
        finally:
            connection.close()

    t = threading.Thread(target=run)
    t.start()
    t.join(20)
    assert not t.is_alive(), "the ledger waited for a doctor lock"


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("change", ["refund", "correct"])
def test_a_change_committed_while_confirming_is_seen(arta, django_user_model, monkeypatch, change):
    """Two patients behind A → B (€100 + €50). A reports all €150. After the first reading, a refund of €500 or a
    correction of the second patient's payment commits from another desk: confirmation sees it and declines."""
    from apps.finance.models import Payment

    with translation.override("en"):
        a, b = doc("Sint A"), doc("Sint B")
        p, q = patient("Pa", b), patient("Qa", b)
        ledger.post(p, D(1000), "EUR", visit=work(p, a, 1000), date=date(2026, 3, 10))
        pay = ledger.post(q, D(500), "EUR", visit=work(q, a, 500), date=date(2026, 3, 11))
        owner = django_user_model.objects.create_superuser("owner", password="x" * 12)
        rep = f3.report(a, b.pk, "EUR", None, None)  # all of it: €150

        def other_desk():
            if change == "refund":
                ledger.refund_service(Payment.objects.get(pk=pay.pk), D(500), reason="synthetic", by="owner",
                                      date=date(2026, 4, 2))
            else:
                ledger.correct(Payment.objects.get(pk=pay.pk), reason="synthetic", by="owner", date=date(2026, 4, 2))

        _on_read(monkeypatch, lambda: _in_thread(other_desk))
        with pytest.raises(ValidationError):
            f3.confirm(rep.pk, owner, None)
        assert not DoctorPayout.objects.exists()
        assert DoctorPaymentReport.objects.get(pk=rep.pk).status == Status.PENDING


@pytest.mark.django_db(transaction=True)
def test_patients_behind_the_line_stay_locked_until_the_confirmation_ends(owes, monkeypatch):
    """The other order: once confirmation has read under the patients' locks, a refund for them waits for it (it
    commits after the payout and shows as an excess); a patient of another line is never held."""
    a, b, p, pay, _reception, owner = owes
    c = doc("Sint C")
    other = patient("Other", c)
    ledger.post(other, D(100), "EUR", visit=work(other, a, 100), date=date(2026, 3, 12))
    rep = f3.report(a, b.pk, "EUR", D(100), None)
    seen = []
    _on_read(monkeypatch, lambda: None, lambda: seen.append((_probe_locked(p), _probe_locked(other))))
    f3.confirm(rep.pk, owner, None)
    assert seen == [(True, False)]
    assert not _probe_locked(p)  # released at commit
    ledger.refund_service(pay, D(500), reason="synthetic", by="owner", date=date(2026, 4, 2))  # €50 owed now
    assert DoctorPayout.objects.get().amount == D(100)  # paid before the refund: the Owner's review shows the excess


@pytest.mark.django_db(transaction=True)
def test_two_confirmations_after_a_refund_settle_only_what_is_owed(owes):
    a, b, _p, pay, reception, owner = owes
    first = f3.report(a, b.pk, "EUR", D(60), reception)
    second = f3.report(a, b.pk, "EUR", D(40), reception)
    ledger.refund_service(pay, D(300), reason="synthetic", by="owner", date=date(2026, 4, 2))  # €70 owed
    both = _at_once(lambda: f3.confirm(first.pk, owner, None), lambda: f3.confirm(second.pk, None, b))
    assert sum(isinstance(r, ValidationError) for r in both) == 1
    assert sum(DoctorPayout.objects.values_list("amount", flat=True)) <= D(70)


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("amount", [None, D(100)])
def test_a_retry_of_the_same_page_waiting_for_the_lock_gets_the_same_report(owes, monkeypatch, amount):
    a, b, *_rest = owes
    ready, lock = threading.Barrier(2), f3._lock_pair

    def both_past_the_first_check(*args):
        ready.wait(10)
        lock(*args)

    monkeypatch.setattr(f3, "_lock_pair", both_past_the_first_check)
    results = _at_once(*[lambda: f3.report(a, b.pk, "EUR", amount, None, "full") for _ in range(2)])
    assert DoctorPaymentReport.objects.count() == 1
    assert all(isinstance(r, DoctorPaymentReport) for r in results) and results[0].pk == results[1].pk
    assert results[0].amount == D(100) and results[0].full_balance == (amount is None)


@pytest.mark.parametrize("first,second", [
    (("EUR", D(10)), ("EUR", D(60))), ((("EUR", None)), ("EUR", D(100))), (("EUR", D(100)), ("EUR", None)),
    (("EUR", D(10)), ("ALL", D(10)))])
def test_the_same_key_with_other_details_is_refused(owes, first, second):
    a, b, p, _pay, reception, _owner = owes
    ledger.post(p, D(1000), "ALL", visit=work(p, a, 1000, "ALL"), date=date(2026, 3, 11))
    original = f3.report(a, b.pk, *first, reception, "page")
    with pytest.raises(ValidationError, match="Refresh the page"):
        f3.report(a, b.pk, *second, reception, "page")
    assert list(DoctorPaymentReport.objects.values_list("pk", "currency", "amount")) == [
        (original.pk, original.currency, original.amount)]
    assert f3.report(a, b.pk, *first, reception, "page") == original  # the same details still give it back


@pytest.mark.django_db(transaction=True)
def test_concurrent_sends_with_one_key_and_other_amounts(owes):
    a, b, *_rest = owes
    results = _at_once(lambda: f3.report(a, b.pk, "EUR", D(10), None, "k"),
                       lambda: f3.report(a, b.pk, "EUR", D(60), None, "k"))
    assert DoctorPaymentReport.objects.count() == 1
    assert sum(isinstance(r, DoctorPaymentReport) for r in results) == 1
    assert sum(isinstance(r, ValidationError) for r in results) == 1


def test_the_page_must_send_its_key_and_the_same_details(owes, client):
    a, b, _p, _pay, reception, _owner = owes
    _unlock(client, reception, a)
    url, line = reverse("finance:mine_payment"), f"{b.pk}:EUR"
    form = _form(client)
    assert form["line"] == line
    c = doc("Sint C")  # an altered line, a missing or foreign key or token: never this form's own
    for bad in ({"key": ""}, {"key": "k1"}, {"key": "x" * 64}, {"seen": ""}, {"seen": form["seen"] + "x"},
                {"key": KEY}, {"line": f"{c.pk}:EUR"}, {"line": f"{b.pk}:ALL"}):
        messages = [m.message for m in client.post(url, dict(form, amount="10", **bad), follow=True).context["messages"]]
        assert any("Refresh the page" in m for m in messages), bad
    assert not DoctorPaymentReport.objects.exists()
    client.post(url, dict(form, amount="10"))
    for lang, words in (("en", "Refresh the page"), ("it", "Aggiorna la pagina"), ("sq", "Rifreskoni faqen")):
        client.cookies[settings.LANGUAGE_COOKIE_NAME] = lang
        page = client.post(url, dict(form, amount="60"), follow=True)
        assert words in page.content.decode()
    assert list(DoctorPaymentReport.objects.values_list("amount", flat=True)) == [D(10)]


def test_the_paying_doctors_login_never_confirms_through_another_code(owes, client, django_user_model):
    """Login = who is signed in; acting doctor = whose code is open. A's own login (Doctor.user) with B's code open
    neither confirms nor rejects A's report; a shared desk login serving A and then B still can."""
    a, b, _p, _pay, reception, _owner = owes
    mine = django_user_model.objects.create_user("sint-a", password="x" * 12)
    a.user = mine
    a.save()
    rep = f3.report(a, b.pk, "EUR", D(30), mine)
    for call in (lambda: f3.confirm(rep.pk, mine, b), lambda: f3.close(rep.pk, mine, b, withdraw=False)):
        with pytest.raises(PermissionDenied):
            call()
    _unlock(client, mine, b)
    assert client.post(reverse("finance:mine_payment"), {"action": "confirm", "pk": rep.pk}).status_code == 404
    assert not DoctorPayout.objects.exists()
    shared = f3.report(a, b.pk, "EUR", D(20), reception)
    assert f3.confirm(shared.pk, reception, b).status == Status.CONFIRMED  # the front desk, B's code


# ---------- F3b cutoff (F3b_cutoff_K1a.md): what the doctor saw, and who the work and the patient belong to ----------

def _post(client, form, **changes):
    page = client.post(reverse("finance:mine_payment"), dict(form, **changes), follow=True)
    return " ".join(m.message for m in page.context["messages"])


@pytest.mark.parametrize("change", ["more", "less", "pending"])
def test_an_empty_amount_reports_only_what_the_doctor_saw(owes, client, change):
    """The page shows €100 open. Before "I paid this" (empty amount): more work (+€50), a refund (−€50) or another
    tab's pending report (−€30) changes what is open. Nothing is saved; the refreshed amount is shown to decide again."""
    a, b, p, pay, reception, _owner = owes
    _unlock(client, reception, a)
    form = _form(client)
    if change == "more":
        ledger.post(p, D(500), "EUR", visit=work(p, a, 500), date=date(2026, 4, 2))
    elif change == "less":
        ledger.refund_service(pay, D(500), reason="synthetic", by="owner", date=date(2026, 4, 2))
    else:
        f3.report(a, b.pk, "EUR", D(30), reception)
    now = {"more": "150", "less": "50", "pending": "70"}[change]
    text = _post(client, form, amount="")
    assert "What is open changed" in text and now in text
    assert not DoctorPaymentReport.objects.filter(full_balance=True).exists()
    _post(client, _form(client), amount="")  # the refreshed page: one click again, for what is open now
    assert DoctorPaymentReport.objects.get(full_balance=True).amount == D(now)


def test_typed_amounts_retries_and_another_doctors_tab(owes, client):
    a, b, p, _pay, reception, _owner = owes
    _unlock(client, reception, a)
    form = _form(client)
    assert "Reported" in _post(client, form, amount="")
    ledger.post(p, D(500), "EUR", visit=work(p, a, 500), date=date(2026, 4, 2))  # open changes after the first save
    assert "Reported" in _post(client, form, amount="")  # the identical retry: the first success, nothing new
    assert list(DoctorPaymentReport.objects.values_list("amount", flat=True)) == [D(100)]
    second = _form(client)  # €50 open now; a typed partial amount needs no match with what was shown
    ledger.post(p, D(600), "EUR", visit=work(p, a, 600), date=date(2026, 4, 3))
    assert "Reported" in _post(client, second, amount="20")
    assert sorted(DoctorPaymentReport.objects.values_list("amount", flat=True)) == [D(20), D(100)]
    third = _form(client)
    _unlock(client, reception, doc("Sint C"))  # another tab opened another doctor's code
    assert "Refresh the page" in _post(client, third, amount="")
    assert DoctorPaymentReport.objects.count() == 2


def test_the_service_keeps_its_own_retry_with_what_was_seen(owes):
    a, b, p, _pay, reception, _owner = owes
    first = f3.report(a, b.pk, "EUR", None, reception, "page", seen=D(100))
    ledger.post(p, D(500), "EUR", visit=work(p, a, 500), date=date(2026, 4, 2))
    assert f3.report(a, b.pk, "EUR", None, reception, "page", seen=D(100)) == first
    with pytest.raises(ValidationError, match="Refresh the page"):
        f3.report(a, b.pk, "EUR", None, reception, "page", seen=D(150))
    with pytest.raises(ValidationError, match="What is open changed"):
        f3.report(a, b.pk, "EUR", None, reception, "other", seen=D(100))
    assert DoctorPaymentReport.objects.count() == 1


def _probe_visit(visit):
    """From another connection: True when an edit of the visit would wait (its row is locked)."""
    from django.db import OperationalError

    from apps.visits.models import Visit

    out = []

    def probe():
        try:
            with transaction.atomic():
                list(Visit._base_manager.select_for_update(nowait=True).filter(pk=visit.pk))
            out.append(False)
        except OperationalError:
            out.append(True)
        finally:
            connection.close()

    t = threading.Thread(target=probe)
    t.start()
    t.join()
    return out[0]


@pytest.mark.django_db(transaction=True)
def test_the_visits_behind_the_line_stay_locked_through_the_payout(owes, monkeypatch):
    """After the reading under locks, the patient's visits (first visit = own doctor; each visit's doctor = the work)
    cannot be edited until the payout is written; another patient's visit stays free."""
    from apps.visits.models import Visit

    a, b, p, _pay, _reception, owner = owes
    other = patient("Other", doc("Sint C"))
    elsewhere = work(other, a, 100)
    rep = f3.report(a, b.pk, "EUR", D(100), None)
    first = Visit.objects.filter(person=p).order_by("date", "pk").first()
    seen, original = [], f3._locked_line

    def after(*args):
        out = original(*args)
        seen.append((_probe_visit(first), _probe_visit(elsewhere)))
        return out

    monkeypatch.setattr(f3, "_locked_line", after)
    f3.confirm(rep.pk, owner, None)
    assert seen == [(True, False)] and DoctorPayout.objects.get().to_doctor == b
    assert not _probe_visit(first)  # released at commit


@pytest.mark.django_db(transaction=True)
def test_a_first_visit_moved_to_another_doctor_while_confirming_is_seen(owes, monkeypatch):
    """The clinic's own edit (save_visit) gives the first visit to C after the first reading: it commits before the
    patients are locked, so the reading under locks sees it and the confirmation is refused; B is never paid."""
    from apps.visits.models import Visit
    from apps.visits.services import save_visit

    a, b, p, _pay, _reception, owner = owes
    c = doc("Sint C")
    rep = f3.report(a, b.pk, "EUR", D(100), None)
    first = Visit.objects.filter(person=p).order_by("date", "pk").first()

    def clinic_edit():
        v = Visit.objects.get(pk=first.pk)
        v.doctor = c
        save_visit(v, [])

    _on_read(monkeypatch, lambda: _in_thread(clinic_edit))
    with pytest.raises(ValidationError, match="changed"):
        f3.confirm(rep.pk, owner, None)
    assert not DoctorPayout.objects.exists()
    assert Visit.objects.get(pk=first.pk).doctor == c


@pytest.mark.django_db(transaction=True)
def test_save_visit_takes_the_patient_lock_first(owes):
    """Lock order everywhere: patient, then visit. save_visit holds the patient, so it and a confirmation go one at a
    time, and no confirmation waits on a visit while holding it."""
    from apps.visits.models import Visit
    from apps.visits.services import save_visit

    _a, _b, p, *_rest = owes
    with transaction.atomic():
        save_visit(Visit.objects.filter(person=p).first(), [])
        assert _probe_locked(p)
    assert not _probe_locked(p)
