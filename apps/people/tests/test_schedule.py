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
    client.force_login(django_user_model.objects.create_user("clinic", password="x" * 12, is_staff=True))
    return client


@pytest.fixture
def person():
    return Person.objects.create(international=True, first_name="Giulia", last_name="Bianchi", phone="+393451234567")


def test_plan_a_video_call_and_it_shows_in_todays_schedule_by_time(logged_in, person):
    today = timezone.localdate()
    url = reverse("people:follow_up_add", args=[person.pk])
    assert 'value="video" selected' in logged_in.get(url, {"kind": "video"}).content.decode()
    logged_in.post(url, {"kind": "video", "due_on": today.isoformat(), "time": "16:30", "reason": "Zoom: implants"})
    logged_in.post(url, {"kind": "call", "due_on": today.isoformat(), "time": "09:15", "reason": "confirm flight"})
    assert [f.time for f in FollowUp.objects.order_by("time")] == [time(9, 15), time(16, 30)]
    html = logged_in.get(reverse("core:home")).content.decode()
    schedule = html.split('id="schedule"')[1].split("Follow-ups")[0]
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
    assert version.display_ref in html.split("Preventivi waiting for an answer")[1]


def test_a_patient_who_accepted_or_booked_travel_is_not_waiting(logged_in, person):
    from apps.people.services import make_patient
    from apps.people.views_work import waiting_quotes

    make_patient(person)
    first = quotes.create_quotation(person)
    quotes.add_service_line(first, Service.objects.get(name_en="Zirconia crown"), 1)
    quotes.mark_sent(first)
    assert list(waiting_quotes()) == [first]
    other = quotes.create_quotation(person)
    quotes.add_service_line(other, Service.objects.get(name_en="Zirconia crown"), 2)
    quotes.mark_sent(other)
    quotes.accept(other)
    assert list(waiting_quotes()) == []  # accepted one: booking flights, not waiting
    person.patient.journey_stage = "travel_booked"
    person.patient.save()
    assert list(waiting_quotes()) == []


def test_today_counts_visits_and_shows_five_with_see_all(logged_in, person):
    from apps.visits.models import Visit

    today = timezone.localdate()
    for i in range(7):
        Visit.objects.create(person=person, number=i + 1, status="booked", date=today + timedelta(days=7 - i))
    for i in range(6):
        FollowUp.objects.create(person=person, due_on=today + timedelta(days=2 + i % 5), reason=f"check {i}")
    html = logged_in.get(reverse("core:home")).content.decode()
    visits = html.split('id="visits"')[1].split("</section>")[0]
    assert '<span class="count">7</span>' in visits and visits.count("lead-row") == 5 and "See all 7" in visits
    card = html.split('id="followups"')[1].split("</section>")[0]  # days 2, 3, 2: under "Next 3 days"
    assert "Next 3 days" in card and sum(card.count(f"check {i}<") for i in range(6)) == 3
    assert reverse("people:coming_up") + "#follow-ups" in html.split('class="glance"')[1].split("</nav>")[0]
    page = logged_in.get(reverse("people:coming_up")).content.decode()
    days = [d.strftime("%d.%m") for d in sorted(today + timedelta(days=n) for n in range(1, 8))]
    found = page.split('id="visits"')[1].split("</section>")[0]
    assert [found.index(d) for d in days] == sorted(found.index(d) for d in days)  # earliest first
    assert page.count("check ") == 6


def test_remove_as_patient_puts_them_back_in_the_leads(logged_in, person):
    from apps.people.models import Lead
    from apps.people.services import convert_lead

    lead = Lead.objects.create(person=person)
    convert_lead(lead, "Giulia", "Bianchi")
    person.refresh_from_db()
    assert person.is_patient
    assert "Remove as patient" in logged_in.get(reverse("people:detail", args=[person.pk]), {"tab": "details"}).content.decode()
    logged_in.post(reverse("people:remove_as_patient", args=[person.pk]))
    person = Person.objects.get(pk=person.pk)
    lead.refresh_from_db()
    assert not person.is_patient and lead.converted_at is None
    direct = Person.objects.create(first_name="Mario", last_name="Rossi")
    from apps.people.services import make_patient

    make_patient(direct)
    logged_in.post(reverse("people:remove_as_patient", args=[direct.pk]))
    assert not Person.objects.get(pk=direct.pk).is_patient and direct.leads.count() == 1


def test_archive_from_the_top_of_the_patient_page_and_bring_back(logged_in, person):
    from apps.people.services import make_patient

    make_patient(person)
    page = logged_in.get(reverse("people:detail", args=[person.pk])).content.decode()
    assert reverse("people:archive", args=[person.pk]) in page.split('class="file-top"')[1].split("</div>")[0]
    response = logged_in.post(reverse("people:archive", args=[person.pk]))
    assert response.url == reverse("people:patient_list")
    assert "Giulia Bianchi archived" in logged_in.get(response.url).content.decode()  # the message, once
    assert "Giulia Bianchi" not in logged_in.get(reverse("people:patient_list")).content.decode()
    assert "Giulia Bianchi" in logged_in.get(reverse("people:archived")).content.decode()
    logged_in.post(reverse("people:archive", args=[person.pk]), {"restore": "1"})
    assert "Giulia Bianchi" in logged_in.get(reverse("people:patient_list")).content.decode()


def test_leads_list_shows_new_not_contacted_first_and_has_contacted(logged_in):
    from apps.people.models import Lead

    fresh = Lead.objects.create(person=Person.objects.create(first_name="Fresh", last_name="Lead"))
    called = Lead.objects.create(person=Person.objects.create(first_name="Called", last_name="Lead",
                                                              last_contacted_at=timezone.now()), stage="contacted")
    default = logged_in.get(reverse("people:lead_list")).content.decode()
    assert "Fresh Lead" in default and "Called Lead" not in default
    contacted = logged_in.get(reverse("people:lead_list"), {"status": "contacted"}).content.decode()
    assert "Called Lead" in contacted and "Fresh Lead" not in contacted
    assert fresh.pk and called.pk


def test_all_follow_ups_page_includes_overdue_and_today(logged_in, person):
    today = timezone.localdate()
    FollowUp.objects.create(person=person, due_on=today - timedelta(days=2), reason="late one")
    FollowUp.objects.create(person=person, due_on=today, reason="today one")
    FollowUp.objects.create(person=person, due_on=today + timedelta(days=20), reason="far one")
    page = logged_in.get(reverse("people:coming_up")).content.decode().split('id="follow-ups"')[1]
    assert page.index("late one") < page.index("today one") < page.index("far one")


def test_today_follow_ups_run_up_to_3_days_ahead_and_leads_show_arrival(logged_in, person):
    from apps.people.models import Lead

    today = timezone.localdate()
    FollowUp.objects.create(person=person, due_on=today + timedelta(days=3), reason="day three")
    FollowUp.objects.create(person=person, due_on=today + timedelta(days=4), reason="day four")
    html = logged_in.get(reverse("core:home")).content.decode()
    card = html.split('id="followups"')[1].split("</section>")[0]
    assert "day three" in card and "day four" not in html and "Later this week" not in html
    person.last_contacted_at = timezone.now()
    person.save()
    Lead.objects.create(person=person, received_at=timezone.now() - timedelta(hours=3))
    leads = logged_in.get(reverse("people:lead_list"), {"status": "all"}).content.decode()
    assert "arrived 3" in leads and "contact " in leads
