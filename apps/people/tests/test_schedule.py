"""Video calls and calls with a time, and the Today page order (2026-10-25)."""

import re
from datetime import time, timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.people.models import ContactEvent, FollowUp, Person
from apps.quotations import services as quotes
from apps.catalogue.models import Service

pytestmark = pytest.mark.django_db


@pytest.fixture
def logged_in(client, django_user_model):
    client.force_login(django_user_model.objects.create_user("clinic", password="x" * 12))
    return client


@pytest.fixture
def person():
    return Person.objects.create(first_name="Giulia", last_name="Bianchi", phone="+393451234567")


def test_plan_a_video_call_and_it_shows_in_todays_schedule_by_time(logged_in, person):
    today = timezone.localdate()
    url = reverse("people:follow_up_add", args=[person.pk])
    assert 'value="video" selected' in logged_in.get(url, {"kind": "video"}).content.decode()
    logged_in.post(url, {"kind": "video", "due_on": today.isoformat(), "time": "16:30", "reason": "Zoom: implants"})
    logged_in.post(url, {"kind": "call", "due_on": today.isoformat(), "time": "09:15", "reason": "confirm flight"})
    assert [f.time for f in FollowUp.objects.order_by("time")] == [time(9, 15), time(16, 30)]
    html = logged_in.get(reverse("core:home")).content.decode()
    schedule = html.split("Today's schedule")[1].split("Follow-ups")[0]
    assert schedule.index("09:15") < schedule.index("16:30") and "Zoom: implants" in schedule


def test_a_call_needs_a_time(logged_in, person):
    response = logged_in.post(reverse("people:follow_up_add", args=[person.pk]),
                              {"kind": "video", "due_on": timezone.localdate().isoformat(), "reason": "x"})
    assert response.status_code == 200 and not FollowUp.objects.exists()


def test_done_on_a_video_call_logs_a_video_call(logged_in, person):
    f = FollowUp.objects.create(person=person, kind="video", due_on=timezone.localdate(), time=time(10))
    page = logged_in.get(reverse("core:home")).content.decode()
    assert f"follow_up={f.pk}&amp;channel=video" in page
    form = logged_in.get(reverse("people:log_contact", args=[person.pk]), {"follow_up": f.pk, "channel": "video"}).content.decode()
    assert re.search(r'value="video"[^>]*checked', form)  # the contact is logged as a video call
    assert ContactEvent.Channel.VIDEO == "video"


def test_tomorrow_and_waiting_preventivs_on_today(logged_in, person):
    FollowUp.objects.create(person=person, kind="video", due_on=timezone.localdate() + timedelta(days=1), time=time(11), reason="second opinion")
    version = quotes.create_quotation(person)
    quotes.add_service_line(version, Service.objects.get(name_en="Zirconia crown"), 2)
    quotes.mark_sent(version)
    html = logged_in.get(reverse("core:home")).content.decode()
    assert "Tomorrow" in html and "second opinion" in html
    assert version.display_ref in html.split("Preventivs waiting for an answer")[1]
