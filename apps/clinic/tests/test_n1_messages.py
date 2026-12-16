"""N1 (ROADMAP N1, PROVAT N01–N02, ../ROADMAP_pilot_gates.md): automatic messages to patients. Only the test provider
(MESSAGES_LIVE is off in tests: nothing leaves the CRM), synthetic patients, and a fixed "now" one day ahead at 10:00
so nothing depends on today's date or the clock."""

import threading
from datetime import datetime, time, timedelta
from decimal import Decimal

import pytest
from django.db import connections
from django.urls import reverse
from django.utils import timezone, translation

from apps.clinic import messaging, providers
from apps.clinic.models import Doctor, Message, MessagingSettings
from apps.core.models import ClinicSettings
from apps.finance import ledger
from apps.people.models import Person
from apps.people.services import add_follow_up, make_patient
from apps.visits import services
from apps.visits.models import Appointment, Visit

from .test_clinic import post, staff  # noqa: F401  (fixtures)

pytestmark = pytest.mark.django_db
S, R = Message.Status, Message.Reason
NOW = timezone.make_aware(datetime.combine(timezone.localdate() + timedelta(days=1), time(10)))


@pytest.fixture(autouse=True)
def clean_provider():
    providers.TEST_SENT.clear()
    providers.TEST_SCRIPT.clear()
    with translation.override("en"):
        yield
    providers.TEST_SCRIPT.clear()


@pytest.fixture
def config():
    clinic = ClinicSettings.get()
    clinic.phone = "+355 4 000 0000"
    clinic.save()
    c = MessagingSettings.get()
    c.active = c.whatsapp = c.sms = c.email = True
    c.save()
    return c


def patient(first="Arta", phone="+355691110000", **extra):
    p = Person.objects.create(first_name=first, last_name="Sintetike", phone=phone,
                              **{"consent_whatsapp": True, **extra})
    make_patient(p)
    return p


def book(person, start, doctor=None):
    return Appointment.objects.get(visit=services.book(person, Appointment(starts_at=start, duration_minutes=30), doctor))


def sent(kind=None):
    return list(Message.objects.filter(status__in=[S.SENT, S.DELIVERED], **({"kind": kind} if kind else {})))


# ---------- N01: one message per deadline and version ----------

def test_one_confirmation_and_one_reminder_per_deadline(config):
    a = book(patient(), NOW + timedelta(days=2, hours=1))
    assert messaging.run(NOW) == 1 and messaging.run(NOW) == 0  # the confirmation, once
    before = a.starts_at - timedelta(hours=24)
    assert messaging.run(before - timedelta(minutes=5)) == 0
    assert messaging.run(before) == 1 and messaging.run(before + timedelta(minutes=5)) == 0  # the reminder, once
    assert len(providers.TEST_SENT) == 2 and len({m["key"] for m in providers.TEST_SENT}) == 2
    local = timezone.localtime(a.starts_at)
    for m in providers.TEST_SENT:
        assert local.strftime("%d.%m.%Y") in m["text"] and "11:00" in m["text"] and "+355 4 000 0000" in m["text"]
        assert m["to"] == "+355691110000" and m["channel"] == "whatsapp"
    assert {m.kind for m in sent()} == {"confirm", "reminder"} and all(m.language == "sq" for m in sent())


def test_moved_twice_then_cancelled(config):
    a = book(patient(), NOW + timedelta(days=3))
    messaging.run(NOW)
    for n, hours in enumerate((2, 4), start=1):  # the patient moves it twice
        a.starts_at = NOW + timedelta(days=3, hours=hours)
        services.save_appointment(a)
        messaging.run(NOW + timedelta(minutes=n))
    assert len(sent("confirm")) == 3  # each time confirmed once
    old = Message.objects.filter(kind="reminder").exclude(key__contains=f":{int(a.starts_at.timestamp())}:")
    assert old.count() == 2 and set(old.values_list("reason", flat=True)) == {R.MOVED}
    for hours in (0, 2, 4):  # the old reminder times, then the new one
        messaging.run(NOW + timedelta(days=2, hours=hours))
    assert len(sent("reminder")) == 1 and f"{timezone.localtime(a.starts_at):%H:%M}" in sent("reminder")[0].text
    a.status = Appointment.Status.CANCELLED
    services.save_appointment(a)
    at = a.starts_at - timedelta(hours=3)
    assert messaging.run(at) == 1 and messaging.run(at) == 0  # the patient who was told hears it is cancelled, once
    assert sent("cancel") and not Message.objects.filter(status=S.PENDING).exists()


def test_cancelled_before_anything_was_sent_sends_nothing(config):
    a = book(patient(), NOW + timedelta(days=2))
    a.status = Appointment.Status.CANCELLED
    services.save_appointment(a)
    for minutes in (0, 60 * 24):
        messaging.run(NOW + timedelta(minutes=minutes))
    assert providers.TEST_SENT == [] and not Message.objects.exists()


def test_two_desks_changing_the_same_appointment(config):
    from django.core.exceptions import ValidationError

    a = book(patient(), NOW + timedelta(days=2))
    page = services.version(a)  # both desks opened it
    first, second = Appointment.objects.get(pk=a.pk), Appointment.objects.get(pk=a.pk)
    first.starts_at += timedelta(hours=1)
    services.save_appointment(first, page)
    second.starts_at += timedelta(hours=2)
    with pytest.raises(ValidationError):
        services.save_appointment(second, page)
    messaging.run(NOW)
    assert [m.key.split(":")[1] for m in sent()] == [str(int(first.starts_at.timestamp()))]


def test_two_appointments_on_one_day_get_one_reminder(config):
    p = patient()
    book(p, NOW + timedelta(days=2))
    book(p, NOW + timedelta(days=2, hours=3))
    messaging.run(NOW)
    assert len(sent("confirm")) == 2
    assert Message.objects.filter(kind="reminder").count() == 1


# ---------- payments: only real debt ----------

def _klinika_debt(staff, pay_by):
    post(staff, paid="4000", pay_by=pay_by.isoformat())  # 10,000 lek, 6,000 still to pay
    person = Person.objects.get(first_name="Arta")
    person.consent_whatsapp = True
    person.save()
    return person, Visit.objects.get(person=person)


def test_payment_before_the_reminder_partial_payment_and_reversal(config, staff):
    person, visit = _klinika_debt(staff, NOW.date() + timedelta(days=1))
    messaging.run(NOW)
    reminder = Message.objects.get(kind="payment")
    assert reminder.status == S.PENDING
    full = ledger.post(person, Decimal("6000"), "ALL", visit=visit)
    messaging.run(NOW + timedelta(minutes=5))
    reminder.refresh_from_db()
    assert (reminder.status, reminder.reason) == (S.CANCELLED, R.PAID)
    ledger.correct(full, reason="wrong amount typed", by="Admin")  # the debt is back before the date
    messaging.run(NOW + timedelta(minutes=10))
    reminder.refresh_from_db()
    assert reminder.status == S.PENDING
    ledger.post(person, Decimal("2000"), "ALL", visit=visit)  # part paid: 4,000 left
    due = reminder.due_at
    assert messaging.run(due) == 1 and messaging.run(due) == 0
    assert "4.000 Lek" in providers.TEST_SENT[0]["text"] and len(providers.TEST_SENT) == 1


def test_no_payment_reminder_with_credit_or_for_future_treatment(config, staff):
    person, visit = _klinika_debt(staff, NOW.date())
    ledger.post(person, Decimal("6000"), "ALL")  # paid ahead without a visit: credit covers the debt
    assert ledger.owed(person) == {}
    messaging.run(NOW)
    planned = Visit.objects.create(person=person, number=9, status=Visit.Status.BOOKED, currency="ALL")
    add_follow_up(person, NOW.date(), reason="rest", rule_key=f"klinika-pay:{planned.pk}")  # not done yet: not owed
    messaging.run(NOW + timedelta(minutes=5))
    assert providers.TEST_SENT == [] and not Message.objects.filter(kind="payment").exists()


# ---------- N02: consent, channels, unknown results ----------

def test_consent_withdrawn_stops_and_given_again_resumes(config):
    p = patient()
    a = book(p, NOW + timedelta(days=2))
    messaging.run(NOW)
    p.consent_whatsapp = False
    p.save()
    messaging.run(NOW + timedelta(minutes=5))
    reminder = Message.objects.get(kind="reminder")
    assert (reminder.status, reminder.reason) == (S.CANCELLED, R.CONSENT)
    assert messaging.run(a.starts_at - timedelta(hours=24)) == 0
    p.consent_whatsapp = True
    p.save()
    assert messaging.run(a.starts_at - timedelta(hours=23)) == 1  # never tried, still before the visit: it goes
    assert len(providers.TEST_SENT) == 2


def test_sms_only_after_a_sure_whatsapp_failure_and_with_sms_consent(config):
    book(patient(consent_sms=True), NOW + timedelta(days=2))
    providers.TEST_SCRIPT.append("failed")
    messaging.run(NOW)
    assert [(m["channel"], m["to"]) for m in providers.TEST_SENT] == [("sms", "+355691110000")]
    without = patient("Besa", phone="+355692220000")
    book(without, NOW + timedelta(days=2, hours=2))
    providers.TEST_SCRIPT.append("failed")
    messaging.run(NOW + timedelta(minutes=5))
    assert len(providers.TEST_SENT) == 1
    failed = Message.objects.get(person=without, kind="confirm")
    assert failed.status == S.FAILED and failed.attempts.get().result == "failed"


def test_an_unknown_result_is_never_sent_again_by_itself(config, client, django_user_model):
    book(patient(), NOW + timedelta(days=2))
    providers.TEST_SCRIPT.append("unknown")  # it reached the provider, the answer was lost
    messaging.run(NOW)
    message = Message.objects.get(kind="confirm")
    assert message.status == S.UNKNOWN and len(providers.TEST_SENT) == 1
    for minutes in (5, 60, 300):
        messaging.run(NOW + timedelta(minutes=minutes))
    assert Message.objects.get(pk=message.pk).status == S.UNKNOWN and len(providers.TEST_SENT) == 1
    client.force_login(django_user_model.objects.create_user("boss", password="x" * 12, is_staff=True))
    client.post(reverse("clinic:message_action", args=[message.pk]), {"action": "retry"})
    messaging.run(NOW + timedelta(minutes=310))
    assert Message.objects.get(pk=message.pk).status == S.SENT
    assert len(providers.TEST_SENT) == 1  # the same key: a provider with idempotency never delivers it twice


def test_network_failures_are_retried_with_growing_waits_then_continue(config):
    book(patient(consent_email=True, email="arta@example.test"), NOW + timedelta(days=2))
    providers.TEST_SCRIPT.extend(["retry", "retry"])
    messaging.run(NOW)
    message = Message.objects.get(kind="confirm")
    assert message.status == S.PENDING and message.next_try_at == NOW + timedelta(minutes=15)
    assert messaging.run(NOW + timedelta(minutes=10)) == 0
    messaging.run(NOW + timedelta(minutes=15))
    assert Message.objects.get(pk=message.pk).next_try_at == NOW + timedelta(minutes=45)
    messaging.run(NOW + timedelta(minutes=45))
    message.refresh_from_db()
    assert message.status == S.SENT and message.channel == "whatsapp" and message.attempts.count() == 3


def test_every_try_failing_moves_to_the_next_agreed_channel(config):
    book(patient(consent_email=True, email="arta@example.test"), NOW + timedelta(days=2))
    providers.TEST_SCRIPT.extend(["retry"] * 3)
    for minutes in (0, 15, 45, 45):
        messaging.run(NOW + timedelta(minutes=minutes))
    message = Message.objects.get(kind="confirm")
    assert message.status == S.SENT and message.channel == "email"
    assert [m["channel"] for m in providers.TEST_SENT] == ["email"]


# ---------- workers, restarts, clinics ----------

@pytest.mark.django_db(transaction=True)
def test_simultaneous_workers_send_each_message_once():
    config = MessagingSettings.get()
    config.active = config.whatsapp = True
    config.save()
    for n in range(6):
        book(patient(f"P{n}", phone=f"+35569333000{n}"), NOW + timedelta(days=2, hours=n))
    results = {messaging.plan: [], messaging.send_due: []}

    def worker(job, barrier):
        try:
            barrier.wait()
            results[job].append(job(NOW))
        finally:
            connections.close_all()

    for job in (messaging.plan, messaging.send_due):  # three planners at once, then three senders at once
        barrier = threading.Barrier(3)
        threads = [threading.Thread(target=worker, args=(job, barrier)) for _ in range(3)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
    assert Message.objects.filter(kind="confirm").count() == 6 and sum(c for c, _ in results[messaging.plan]) == 12
    assert sum(results[messaging.send_due]) == 6 and len(results[messaging.send_due]) == 3
    assert len(providers.TEST_SENT) == 6 and len({m["key"] for m in providers.TEST_SENT}) == 6


def test_no_duplicate_after_a_worker_stops_while_sending(config):
    book(patient(), NOW + timedelta(days=2))
    messaging.plan(NOW)
    claimed = messaging._claim(config, NOW)  # the worker took it, then the server restarted before any answer
    assert claimed and Message.objects.get(pk=claimed.pk).status == S.SENDING
    assert messaging.run(NOW + timedelta(minutes=5)) == 0
    messaging.run(NOW + timedelta(minutes=15))
    message = Message.objects.get(pk=claimed.pk)
    assert (message.status, message.reason) == (S.UNKNOWN, R.STOPPED) and providers.TEST_SENT == []
    assert messaging.mark_arrived(message) and Message.objects.get(pk=claimed.pk).status == S.DELIVERED


def test_two_clinics_with_the_same_names_and_phones(config):
    """The same name and family phone: each appointment its own message. A second clinic's copy has its own key, so
    the same row number there never collides with this clinic's at a shared provider."""
    one, two = patient(), patient()
    book(one, NOW + timedelta(days=2), Doctor.objects.create(name="A"))
    book(two, NOW + timedelta(days=2), Doctor.objects.create(name="B"))
    messaging.run(NOW)
    assert len(providers.TEST_SENT) == 2 and {m.person_id for m in sent()} == {one.pk, two.pk}
    Message.objects.all().delete()  # clinic B: its own database, the same patients, ids and phones
    config.clinic_key = "clinic-b"
    config.save()
    messaging.run(NOW)
    keys = [m["key"] for m in providers.TEST_SENT]
    assert len(keys) == 4 and len(set(keys)) == 4 and sum(k.startswith("clinic-b:") for k in keys) == 2


# ---------- settings: hours, time zone, language, switches ----------

def test_sending_hours_and_time_zone(config):
    book(patient(), NOW + timedelta(days=2))
    evening = NOW.replace(hour=21)
    assert messaging.run(evening) == 0 and Message.objects.get(kind="confirm").status == S.PENDING
    config.time_zone = "America/New_York"  # 10:00 in Tirana is 04:00 there
    config.save()
    assert messaging.run(NOW + timedelta(days=1)) == 0
    config.time_zone = "Europe/Tirane"
    config.save()
    assert messaging.run(NOW + timedelta(days=1)) == 2  # the confirmation that waited, and the reminder due now


def test_each_patient_in_their_language(config):
    local = patient()
    italian = patient("Giulia", phone="+393451110000", international=True, preferred_language="it")
    english = patient("Kate", phone="+447700900000", international=True, preferred_language="it", message_language="en")
    for n, p in enumerate((local, italian, english)):
        book(p, NOW + timedelta(days=2, hours=n))
    messaging.run(NOW)
    assert {m.person.first_name: m.language for m in sent()} == {"Arta": "sq", "Giulia": "it", "Kate": "en"}


def test_sms_uses_plain_letters_and_the_other_channels_keep_theirs(config):
    """Owner, 2026-12-16: one "ë" makes an SMS cost three."""
    book(patient("Zoë", consent_whatsapp=False, consent_sms=True), NOW + timedelta(days=2))
    book(patient("Besë", phone="+355692220000"), NOW + timedelta(days=2, hours=2))
    messaging.run(NOW)
    texts = {m["channel"]: m["text"] for m in providers.TEST_SENT}
    assert "Zoe" in texts["sms"] and not set(texts["sms"]) & set("ëËçÇ") and len(texts["sms"]) <= 160
    assert "Besë" in texts["whatsapp"]


def test_the_key_of_the_number_hashes_never_enters_the_history():
    from apps.audit.models import AuditLog

    key = MessagingSettings.get().clinic_key
    rows = AuditLog.objects.filter(content_type__model="messagingsettings")
    assert rows.exists() and key not in str(list(rows.values()))


def test_the_texts_exist_in_albanian_italian_and_english():
    for text in messaging.TEXTS.values():
        english = str(text)
        for code in ("sq", "it"):
            with translation.override(code):
                assert str(text) != english, (code, english)


def test_switching_off_cancels_waiting_ones_and_on_again_brings_them_back(config):
    book(patient(), NOW + timedelta(days=2))
    messaging.plan(NOW - timedelta(hours=20))  # planned yesterday evening, outside the sending hours
    config.active = False
    config.save()
    messaging.run(NOW)
    assert set(Message.objects.values_list("status", "reason")) == {(S.CANCELLED, R.OFF)}
    config.active = True
    config.save()
    assert messaging.run(NOW) == 1 and len(providers.TEST_SENT) == 1


def test_after_treatment_and_check_ups(config):
    config.aftercare_days, config.checkup_months = 1, 6
    config.save()
    p = patient()
    Visit.objects.create(person=p, number=1, status=Visit.Status.DONE, currency="ALL", date=NOW.date() - timedelta(days=1),
                         done_at=NOW - timedelta(days=1))  # the after-treatment message is due now
    klinika = add_follow_up(p, NOW.date(), reason="Kontroll", rule_key="klinika:999")
    messaging.run(NOW)
    assert sorted(m.kind for m in sent()) == ["aftercare", "checkup"]
    assert Message.objects.get(kind="checkup").follow_up == klinika
    messaging.run(NOW + timedelta(minutes=5))
    assert len(providers.TEST_SENT) == 2


def test_recurring_check_up_months_after_the_last_visit(config):
    from apps.clinic.services import months_later

    config.checkup_months = 6
    config.save()
    p = patient()
    last = NOW.date() - timedelta(days=183)
    at = timezone.make_aware(datetime.combine(months_later(last, 6), time(10)))  # the day it falls due
    old = at - timedelta(days=30)
    Visit.objects.create(person=p, number=1, status=Visit.Status.DONE, currency="ALL", date=last, done_at=old)
    messaging.run(at)
    assert [m.kind for m in sent()] == ["checkup"]
    other = patient("Besa", phone="+355694440000")
    Visit.objects.create(person=other, number=1, status=Visit.Status.DONE, currency="ALL", date=last, done_at=old)
    book(other, at + timedelta(days=10))  # already coming back: no check-up reminder
    messaging.run(at + timedelta(minutes=5))
    assert not Message.objects.filter(person=other, kind="checkup").exists()


# ---------- the pages ----------

def test_messages_page_for_staff_hides_owner_only_and_settings_are_the_owners(config, staff, client,
                                                                             django_user_model):
    seen, hidden = patient(), patient("Hidden", phone="+355695550000", owner_only=True)
    book(seen, NOW + timedelta(days=2))
    book(hidden, NOW + timedelta(days=2, hours=2))
    providers.TEST_SCRIPT.extend(["failed", "failed"])
    messaging.run(NOW)
    page = staff.get(reverse("clinic:messages") + "?show=problems").content.decode()
    assert "Arta" in page and "Hidden" not in page
    secret = Message.objects.get(person=hidden, kind="confirm")
    assert staff.post(reverse("clinic:message_action", args=[secret.pk]), {"action": "retry"}).status_code == 404
    mine = Message.objects.get(person=seen, kind="confirm")
    staff.post(reverse("clinic:message_action", args=[mine.pk]), {"action": "retry"})
    assert Message.objects.get(pk=mine.pk).status == S.PENDING
    assert staff.get(reverse("clinic:home")).status_code == 200
    assert staff.get(reverse("clinic:messaging")).status_code == 404
    client.force_login(django_user_model.objects.create_user("own", password="x" * 12, is_staff=True, is_superuser=True))
    data = {"active": "on", "confirm": "on", "reminder_hours": 24, "reminder2_hours": 2, "aftercare_days": 0,
            "checkup_months": 0, "whatsapp": "on", "sms_provider": "test", "send_from": "20:00", "send_until": "09:00",
            "time_zone": "Europe/Tirane", "max_tries": 3, "retry_minutes": 15}
    assert client.post(reverse("clinic:messaging"), data).status_code == 200  # hours the wrong way round
    data.update(send_from="09:00", send_until="20:00")
    assert client.post(reverse("clinic:messaging"), data).status_code == 302
    assert MessagingSettings.get().reminder2_hours == 2


def test_sample_data_with_messages_can_still_be_removed(config):
    from django.core.management import call_command

    p = patient(is_sample=True)
    book(p, NOW + timedelta(days=2))
    messaging.run(NOW)
    assert Message.objects.filter(person=p).exists()
    call_command("purge_sample_data", "--yes")
    assert not Message.objects.exists() and not Person.all_objects.filter(pk=p.pk).exists()


def test_klinika_new_patient_agrees_to_whatsapp_with_one_tick(staff):
    staff.post(reverse("clinic:register"), {"first_name": "Dea", "phone": "069 111 2222", "consent_whatsapp": "on",
                                            "action": "save"})
    staff.post(reverse("clinic:register"), {"first_name": "Ema", "action": "save"})
    assert Person.objects.get(first_name="Dea").consent_whatsapp and not Person.objects.get(first_name="Ema").consent_whatsapp
