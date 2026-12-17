"""ID1 inbox on phone and desktop with synthetic callbacks only."""
from django.urls import reverse
from playwright.sync_api import expect

from apps.clinic.tests.test_id1_replies import event, original, post, url  # noqa: F401
from apps.clinic.tests.test_n1_messages import clean_provider, config  # noqa: F401


def test_reply_review(owner, live_server, client, original, url):
    page = owner
    a = original.appointment
    start = a.starts_at
    assert post(client, url, event(original), event(original, id="change", text={"body": "Cambia orario"})).status_code == 200
    page.goto(live_server.url + reverse("clinic:messages"))
    page.locator(f'a[href="{reverse("clinic:replies")}"]').click()
    expect(page.locator("article")).to_have_count(2)
    expect(page.get_by_text("Conflicting replies", exact=False)).to_have_count(2)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
    page.locator("article").filter(has_text="Time change requested").locator("button").click()
    expect(page.locator("article")).to_have_count(1)
    page.locator('a[href="?show=reviewed"]').click()
    expect(page.get_by_text("Time change requested")).to_be_visible()
    a.refresh_from_db()
    assert a.status == a.Status.PLANNED and a.starts_at == start
