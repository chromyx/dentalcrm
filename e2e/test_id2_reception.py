from datetime import timedelta

from django.urls import reverse
from django.utils import timezone
from playwright.sync_api import expect

from apps.clinic.tests.test_id1_replies import event, original, post, url  # noqa: F401
from apps.clinic.tests.test_n1_messages import clean_provider, config  # noqa: F401


def test_reception_move(owner, live_server, client, original, url):
    a = original.appointment
    old = a.starts_at
    new = old + timedelta(hours=2)
    assert post(client, url, event(original, text={"body": "reschedule"})).status_code == 200
    owner.goto(live_server.url + reverse("clinic:replies"))
    owner.locator(f'a[href="{reverse("clinic:reception")}"]').click()
    owner.locator('button[value="claim"]').click()
    owner.locator('input[name="when"]').fill(timezone.localtime(new).strftime("%Y-%m-%dT%H:%M"))
    owner.locator('button[value="offer"]').click()
    expect(owner.get_by_text("Proposed time", exact=False).first).to_be_visible()
    a.refresh_from_db()
    assert a.starts_at == old
    owner.locator('a[href="?show=open"]').first.wait_for()  # 2026-12-17: the decision is on the card, not folded
    owner.locator('input[name="confirmed"]').check()
    assert owner.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
    owner.locator('button[value="move"]').click()
    expect(owner.locator("article")).to_have_count(0)
    owner.locator('a[href="?show=closed"]').click()
    expect(owner.locator("article")).to_have_count(1)
    a.refresh_from_db()
    assert a.starts_at == new
