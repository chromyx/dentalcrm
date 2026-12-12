from datetime import timedelta

import pytest
from django.core.exceptions import ValidationError
from django.urls import reverse
from django.utils import timezone

from apps.people import services
from apps.people.models import ContactEvent, FollowUp, Lead, LeadStageChange, Person

pytestmark = pytest.mark.django_db


@pytest.fixture
def logged_in(client, django_user_model):
    client.force_login(django_user_model.objects.create_user("clinic", password="x" * 12, is_staff=True))
    return client


@pytest.fixture
def lead():
    return Lead.objects.create(person=Person.objects.create(social_handle="marco.rossi_92", phone="+393451234567"))


def log(client, person, **data):
    base = {"channel": "whatsapp", "outcome": "reached", "summary": "", "follow_up": "",
            "at": timezone.localtime().strftime("%Y-%m-%dT%H:%M")}
    base.update(data)
    return client.post(reverse("people:log_contact", args=[person.pk]), base)


class TestLogContact:
    def test_log_contact_updates_last_contacted_and_moves_new_lead(self, logged_in, lead):
        response = log(logged_in, lead.person, summary="Wants zirconia, sending info")
        assert response.status_code == 302
        lead.refresh_from_db()
        lead.person.refresh_from_db()
        assert ContactEvent.objects.get().summary == "Wants zirconia, sending info"
        assert lead.person.last_contacted_at is not None and lead.person.days_since_contact == 0
        assert lead.stage == Lead.Stage.CONTACTED
        assert LeadStageChange.objects.get().to_stage == Lead.Stage.CONTACTED

    def test_no_answer_does_not_move_new_lead(self, logged_in, lead):
        log(logged_in, lead.person, outcome="no_answer", channel="call")
        lead.refresh_from_db()
        assert lead.stage == Lead.Stage.NEW

    def test_plan_next_follow_up_in_two_days(self, logged_in, lead):
        log(logged_in, lead.person, follow_up="2", follow_up_reason="Send preventiv")
        f = FollowUp.objects.get()
        assert f.due_on == timezone.localdate() + timedelta(days=2) and f.reason == "Send preventiv"

    def test_pick_a_date_requires_the_date(self, logged_in, lead):
        response = log(logged_in, lead.person, follow_up="date")
        assert response.status_code == 200 and not ContactEvent.objects.exists()

    def test_answering_a_follow_up_closes_it(self, logged_in, lead):
        f = services.add_follow_up(lead.person, timezone.localdate(), "Call back")
        logged_in.post(reverse("people:log_contact", args=[lead.person.pk]) + f"?follow_up={f.pk}", {
            "channel": "call", "outcome": "interested", "follow_up": "7", "close_follow_up": f.pk,
            "at": timezone.localtime().strftime("%Y-%m-%dT%H:%M"),
        })
        f.refresh_from_db()
        assert f.status == FollowUp.Status.DONE and f.result == "Interested"
        assert FollowUp.objects.filter(status=FollowUp.Status.OPEN).count() == 1  # the next one

    def test_stage_change_with_contact_and_lost_needs_reason(self, logged_in, lead):
        response = log(logged_in, lead.person, stage="lost")
        assert response.status_code == 200 and not ContactEvent.objects.exists()
        log(logged_in, lead.person, stage="lost", lost_reason="Went to another clinic")
        lead.refresh_from_db()
        assert (lead.stage, lead.lost_reason) == (Lead.Stage.LOST, "Went to another clinic")

    def test_earlier_contact_and_correction_recalculate_last_contacted(self, logged_in, lead):
        three_days_ago = timezone.localtime() - timedelta(days=3)
        log(logged_in, lead.person, at=three_days_ago.strftime("%Y-%m-%dT%H:%M"))
        lead.person.refresh_from_db()
        assert lead.person.days_since_contact == 3
        contact = ContactEvent.objects.get()
        logged_in.post(reverse("people:contact_edit", args=[contact.pk]), {
            "at": timezone.localtime().strftime("%Y-%m-%dT%H:%M"), "channel": "call", "outcome": "reached", "summary": "fixed",
        })
        lead.person.refresh_from_db()
        assert lead.person.days_since_contact == 0
        logged_in.post(reverse("people:contact_edit", args=[contact.pk]), {"archive": "1"})
        lead.person.refresh_from_db()
        assert lead.person.last_contacted_at is None

    def test_whatsapp_button_offers_logging_and_form_preselects_channel(self, logged_in, lead):
        html = logged_in.get(reverse("people:detail", args=[lead.person.pk])).content.decode()
        assert f'{reverse("people:log_contact", args=[lead.person.pk])}?channel=whatsapp' in html
        form = logged_in.get(reverse("people:log_contact", args=[lead.person.pk]), {"channel": "call"}).content.decode()
        assert 'value="call" id="id_channel_1" checked' in form or ('value="call"' in form and "checked" in form)


class TestFollowUps:
    def test_rule_key_never_duplicates(self, lead):
        for _ in range(3):
            services.add_follow_up(lead.person, timezone.localdate(), "Preventiv sent", rule_key="quote-sent:1")
        assert FollowUp.objects.count() == 1

    def test_move_and_cancel(self, logged_in, lead):
        f = services.add_follow_up(lead.person, timezone.localdate(), "Call")
        logged_in.post(reverse("people:follow_up_edit", args=[f.pk]), {"due_on": "2030-01-02", "reason": "Call"})
        f.refresh_from_db()
        assert str(f.due_on) == "2030-01-02"
        logged_in.post(reverse("people:follow_up_edit", args=[f.pk]), {"cancel": "1"})
        f.refresh_from_db()
        assert f.status == FollowUp.Status.CANCELLED

    def test_lead_form_follow_up_date_becomes_follow_up(self, logged_in):
        logged_in.post(reverse("people:lead_create"), {"name": "a.b", "received_at": "2026-10-25T10:00", "follow_up_on": "2030-01-05"})
        assert str(FollowUp.objects.get().due_on) == "2030-01-05"


class TestStages:
    def test_change_stage_records_history(self, lead):
        services.change_stage(lead, Lead.Stage.INTERESTED)
        services.change_stage(lead, Lead.Stage.INTERESTED)  # no-op
        assert LeadStageChange.objects.count() == 1

    def test_unknown_stage_refused(self, lead):
        with pytest.raises(ValidationError):
            services.change_stage(lead, "nonsense")

    def test_board_drag_endpoint(self, logged_in, lead):
        url = reverse("people:lead_stage", args=[lead.pk])
        ok = logged_in.post(url, {"stage": "interested"}, HTTP_X_REQUESTED_WITH="fetch")
        assert ok.json() == {"ok": True, "stage": "interested"}
        bad = logged_in.post(url, {"stage": "lost"}, HTTP_X_REQUESTED_WITH="fetch")
        assert bad.status_code == 400 and not bad.json()["ok"]


class TestWorkScreens:
    def test_today_lists_overdue_due_new_and_cold(self, logged_in, lead):
        cold = Lead.objects.create(person=Person.objects.create(first_name="Cold", last_name="Lead"))
        cold.person.last_contacted_at = timezone.now() - timedelta(days=10)
        cold.person.save()
        overdue_person = Person.objects.create(first_name="Over", last_name="Due")
        services.add_follow_up(overdue_person, timezone.localdate() - timedelta(days=2), "Late call")
        today_person = Person.objects.create(first_name="Due", last_name="Today")
        services.add_follow_up(today_person, timezone.localdate(), "Today call")
        html = logged_in.get(reverse("core:home")).content.decode()
        assert "Late call" in html and "Today call" in html
        assert "marco.rossi_92" in html  # new lead never contacted
        assert "Cold Lead" in html
        overdue_rows = html.count('work-row overdue')
        assert overdue_rows == 1  # only the late one is marked overdue

    def test_board_groups_by_stage_and_marks_stale(self, logged_in, lead):
        services.change_stage(lead, Lead.Stage.INTERESTED)
        html = logged_in.get(reverse("people:lead_board")).content.decode()
        interested_col = html.split('class="board-col" data-stage="interested"')[1].split('class="board-col"')[0]
        assert "marco.rossi_92" in interested_col and "lead-card stale" in html

    def test_board_arrived_lead_is_not_chased(self, logged_in, lead):
        services.change_stage(lead, Lead.Stage.ARRIVED)
        html = logged_in.get(reverse("people:lead_board")).content.decode()
        col = html.split('class="board-col" data-stage="arrived"')[1].split('class="board-col"')[0]
        assert "marco.rossi_92" in col and "not contacted yet" not in col and "stale" not in col

    def test_board_shows_newest_first_and_uncontacted_on_top(self, logged_in):
        now = timezone.now()
        for name, days in (("Oldest", 5), ("Newest", 0), ("Middle", 2)):
            Lead.objects.create(person=Person.objects.create(first_name=name, last_name="L"), received_at=now - timedelta(days=days))
        Lead.objects.create(person=Person.objects.create(first_name="Called", last_name="L", last_contacted_at=now),
                            received_at=now + timedelta(minutes=1))
        html = logged_in.get(reverse("people:lead_board")).content.decode()
        order = [html.index(n + " L") for n in ("Newest", "Middle", "Oldest", "Called")]
        assert order == sorted(order)

    def test_board_hides_lost(self, logged_in, lead):
        services.change_stage(lead, Lead.Stage.LOST, lost_reason="price")
        assert "marco.rossi_92" not in logged_in.get(reverse("people:lead_board")).content.decode()

    def test_global_search_finds_people_and_campaigns(self, logged_in, lead):
        Lead.objects.create(person=Person.objects.create(first_name="Anna"), campaign_name="Zirconia promo")
        html = logged_in.get(reverse("people:search"), {"q": "zirconia"}).content.decode()
        assert "Anna" in html and "Zirconia promo" in html
        assert "marco.rossi_92" in logged_in.get(reverse("people:search"), {"q": "4567"}).content.decode()

    def test_patient_file_shows_timeline_and_follow_ups(self, logged_in, lead):
        services.log_contact(lead.person, "call", "interested", summary="Likes the offer",
                             next_follow_up=timezone.localdate() + timedelta(days=1), follow_up_reason="Send PDF")
        html = logged_in.get(reverse("people:detail", args=[lead.person.pk])).content.decode()
        assert "Likes the offer" in html and "Send PDF" in html and "Lead received" in html


def test_patient_file_title_is_just_the_name(logged_in, lead):
    html = logged_in.get(reverse("people:detail", args=[lead.person.pk])).content.decode()
    title = html.split("<title>")[1].split("</title>")[0]
    assert title.startswith("marco.rossi_92") and "<script" not in title and "script" not in html.split("<body>")[0].split("</title>")[0]
    assert html.count("After tapping Call") == 1


def test_a_logged_contact_closes_open_follow_ups_and_plans_none_by_itself():
    from datetime import timedelta

    from django.utils import timezone

    from apps.people import services
    from apps.people.models import FollowUp, Lead, Person

    person = Person.objects.create(first_name="Auto", last_name="Check")
    Lead.objects.create(person=person)
    today = FollowUp.objects.create(person=person, due_on=timezone.localdate(), reason="call today")
    later = FollowUp.objects.create(person=person, due_on=timezone.localdate() + timedelta(days=2), reason="check later")
    call = FollowUp.objects.create(person=person, due_on=timezone.localdate() + timedelta(days=3), kind="call",
                                   time=timezone.now().time(), reason="booked call")
    services.log_contact(person, "whatsapp", "reached")
    for f in (today, later, call):
        f.refresh_from_db()
    assert today.status == later.status == FollowUp.Status.DONE  # contacted: done, whatever the date
    assert call.status == FollowUp.Status.OPEN  # a call booked at a time keeps its date
    assert not person.follow_ups.filter(status=FollowUp.Status.OPEN, kind="follow_up").exists()  # none planned by itself
    services.log_contact(person, "call", "reached", next_follow_up=timezone.localdate() + timedelta(days=5))
    assert person.follow_ups.filter(status=FollowUp.Status.OPEN, kind="follow_up").count() == 1  # the one chosen
