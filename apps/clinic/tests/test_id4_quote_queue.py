from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.audit.models import AuditLog
from apps.clinic import messaging, quote_queue
from apps.clinic.models import (Doctor, MessagingSettings, QuoteTask, ReceptionTask, WaitEntry, WhatsAppReply,
                                WhatsAppSettings)
from apps.core.models import ClinicSettings
from apps.people.models import ContactEvent, FollowUp, Person
from apps.quotations import services
from apps.quotations.tests.test_pdf import michele
from apps.quotations.tests.test_screens import row, save
from apps.visits.models import Appointment
from apps.visits.services import version as version_of

from .test_id1_replies import event, post
from .test_n1_messages import NOW, book, clean_provider, sent  # noqa: F401

pytestmark = pytest.mark.django_db


@pytest.fixture
def quote(settings, client, django_user_model):
    settings.KARTELA_PLAN = "pro"
    config = MessagingSettings.get()
    config.quote_tasks = True
    config.save(update_fields=["quote_tasks"])
    clinic = ClinicSettings.get()
    clinic.followup_after_quote_days = 2
    clinic.save(update_fields=["followup_after_quote_days"])
    version = michele()
    person = version.quotation.person
    person.email = "synthetic@example.invalid"
    person.consent_email = True
    person.save(update_fields=["email", "consent_email"])
    services.mark_sent(version)
    desk = django_user_model.objects.create_user("reception")
    client.force_login(desk)
    return version


def test_quote_has_two_tasks_and_no_old_reminder(quote, client):
    quote_queue.schedule(quote)
    today = timezone.localdate(quote.sent_at)
    assert list(QuoteTask.objects.order_by("day").values_list("day", "due")) == [
        (7, today + timedelta(days=7)), (30, today + timedelta(days=30))]
    assert not FollowUp.objects.filter(rule_key=f"quote-sent:{quote.pk}").exists()
    queue = reverse("clinic:quote_queue")
    assert len(client.get(queue + "?show=upcoming").context["page"]) == 2
    task = QuoteTask.objects.get(day=7)
    path = reverse("clinic:quote_action", args=[task.pk])
    today = timezone.localdate()
    QuoteTask.objects.filter(pk=task.pk).update(due=today)
    client.post(path, {"action": "claim", "revision": 0})
    client.post(path, {"action": "no_answer", "revision": 1})
    assert QuoteTask.objects.get(day=7).outcome == "no_answer"
    assert QuoteTask.objects.get(day=30).outcome == ""
    ContactEvent.objects.create(person=quote.quotation.person, outcome="replied")
    quote_queue.refresh()
    assert QuoteTask.objects.get(day=30).outcome == "replied"


def test_consent_removal_and_package_gate(quote, client, settings):
    person = quote.quotation.person
    person.consent_email = False
    person.save(update_fields=["consent_email"])
    quote_queue.refresh()
    assert list(set(QuoteTask.objects.values_list("outcome", flat=True))) == ["consent"]
    settings.KARTELA_PLAN = "klinika"
    page = client.get(reverse("clinic:quote_queue"))  # A3: refused before the view, "not in this clinic's plan"
    assert page.status_code == 403 and b"Switched off by the clinic" not in page.content


@pytest.mark.parametrize("consent, said", [(True, b"A follow-up was planned."), (False, b"No follow-up was planned.")])
def test_the_desk_is_told_whether_a_follow_up_was_planned(quote, client, consent, said):
    version = michele()
    person = version.quotation.person
    person.phone, person.consent_whatsapp = "+355691110000", consent
    person.save()
    save(client, version, action="save_send", lines=[row("Zirconia crown")])
    page = client.get(reverse("quotations:version", args=[version.pk]))
    assert said in page.content
    assert version.reception_tasks.exists() == consent


# ---------- who answered: only a sure sender closes the tasks ----------

@pytest.fixture
def asked(quote, client, settings):
    """The quotation's patient also has a booking from before it, whose WhatsApp confirmation they may answer."""
    settings.WHATSAPP_APP_SECRET, settings.WHATSAPP_VERIFY_TOKEN = "synthetic", "challenge-token"
    WhatsAppSettings.objects.create(pk=1, phone_number_id="123")
    config = MessagingSettings.get()
    config.active = config.whatsapp = True
    config.save()
    person = quote.quotation.person
    person.phone, person.consent_whatsapp = "+355691110000", True
    person.save()
    a = book(person, NOW + timedelta(days=2))
    Appointment.objects.filter(pk=a.pk).update(created_at=quote.sent_at - timedelta(days=1))
    messaging.run(NOW)

    def answer(**changes):
        assert post(client, reverse("clinic:whatsapp_webhook"), event(sent("confirm")[0], **changes)).status_code == 200
        quote_queue.refresh()
        return set(QuoteTask.objects.values_list("outcome", flat=True))
    return answer


def test_an_identified_answer_closes_both_tasks(asked):
    assert asked(text={"body": "Po"}) == {"replied"}


def test_an_unclear_text_from_the_identified_patient_is_still_their_answer(asked):
    assert asked(text={"body": "Po, por më vonë"}) == {"replied"}
    assert WhatsAppReply.objects.get().intent == "review"


@pytest.mark.parametrize("field", ["phone", "phone_alt"])
def test_a_shared_number_goes_to_review_and_closes_nothing(asked, client, field):
    Person.objects.create(first_name="Motra", last_name="Sintetike", **{field: "+355691110000"})
    assert asked(text={"body": "Po"}) == {""}
    page = client.get(reverse("clinic:replies")).content
    assert b"Several patients use this number" in page and b"Awaiting review" in page


@pytest.mark.parametrize("changes", [{"context": {}}, {"context": {"id": "someone-else"}}, {"from": "355691119999"}],
                         ids=["free_text", "unknown_message", "other_number"])
def test_an_unclear_sender_goes_to_review_and_closes_nothing(asked, client, django_user_model, changes):
    assert asked(**changes) == {""}
    reply = WhatsAppReply.objects.get()
    assert reply.original is None and reply.intent == "review" and reply.reviewed_at is None
    client.force_login(django_user_model.objects.create_superuser("owner", password="synthetic-only"))
    assert b"No matching appointment" in client.get(reverse("clinic:replies")).content


def test_a_withdrawn_consent_stays_withdrawn(asked, quote):
    person = quote.quotation.person
    person.consent_email = False
    person.save()
    quote_queue.refresh()
    assert asked(text={"body": "Po"}) == {"consent"}
    person.refresh_from_db()
    assert person.consent_email is False


# ---------- the history ----------

def test_what_the_desk_does_is_in_the_history_and_the_crms_own_work_is_not(asked, quote, client, django_user_model):
    mine = AuditLog.objects.filter(content_type__app_label="clinic", content_type__model__in=[
        "quotetask", "waitentry", "waitoffer", "receptiontask", "whatsappreply"])
    assert not mine.exists()  # two tasks made by the CRM
    task = QuoteTask.objects.get(day=7)
    path = reverse("clinic:quote_action", args=[task.pk])
    client.post(path, {"action": "claim", "revision": 0})
    client.post(path, {"action": "closed", "revision": 1})
    assert mine.filter(content_type__model="quotetask", user_label="reception").count() == 3  # claim, close, its sibling
    assert asked(text={"body": "reschedule"}) == {"closed"}
    reply = WhatsAppReply.objects.get()
    assert not mine.filter(content_type__model="whatsappreply").exists()
    client.post(reverse("clinic:review_reply", args=[reply.pk]))
    log = mine.get(content_type__model="whatsappreply")
    assert log.user_label == "reception" and not {"sender_encrypted", "blocked_number"} & set(log.changes)
    request = ReceptionTask.objects.get()
    client.post(reverse("clinic:reception_update", args=[request.pk]), {
        "action": "claim", "revision": request.revision, "slot": version_of(request.appointment)})
    assert mine.filter(content_type__model="receptiontask", user_label="reception").count() == 1
    person = quote.quotation.person
    assert not any(person.last_name in text for text in mine.values_list("object_repr", flat=True))  # Admins read these


def test_the_waiting_list_is_in_the_history(quote, client):
    doctor = Doctor.objects.create(name="Doctor Test")
    person = quote.quotation.person
    client.post(reverse("clinic:waitlist") + f"?person={person.pk}", {
        "doctor": doctor.pk, "minutes": 30, "until": timezone.localdate() + timedelta(days=5), "consent": "on"})
    entry = WaitEntry.objects.get()
    client.post(reverse("clinic:wait_decide", args=[entry.pk]), {"action": "leave"})
    logs = AuditLog.objects.filter(content_type__model="waitentry", object_id=str(entry.pk))
    assert sorted(logs.values_list("action", "user_label")) == [("create", "reception"), ("update", "reception")]
