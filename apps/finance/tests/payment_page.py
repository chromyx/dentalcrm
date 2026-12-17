"""Test helper: Money tab → + Payment the way a desk does it: Check the payment, then Save the reviewed check."""

from django.urls import reverse


def hidden(html, name):
    marker = f'name="{name}" value="'
    return html.split(marker)[1].split('"')[0] if marker in html else None


def check_and_save(client, person, data):
    """Returns the Save's response, or the check's when it stopped there (an error, or "at the next visit")."""
    url = reverse("finance:payment_create", args=[person.pk])
    check = client.post(url, data)
    review = hidden(check.content.decode(), "review") if check.status_code == 200 else None
    if not review:
        return check
    return client.post(url, {**data, "request_key": hidden(check.content.decode(), "request_key"), "review": review,
                             "confirm": "1"})


def klinika_check_and_save(client, url, data, *, second=False):
    """Klinika's payment pages (F1c review): Check (the page's own button), then Save the checked values exactly as
    they were, with the "second payment" box ticked when asked. Returns the Save's response, or the check's when it
    stopped there (an error, nothing to check)."""
    check = client.post(url, data)
    review = hidden(check.content.decode(), "review") if check.status_code == 200 else None
    if not review:
        return check
    extra = {"second": hidden(check.content.decode(), "second")} if second else {}
    return client.post(url, {**data, "review": review, "action": "save_payment", **extra})
