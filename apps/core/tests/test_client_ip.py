"""Each device apart behind the proxy (2026-12-19): on the server every request came from the proxy's private address,
so five wrong passwords on one phone locked that user out on every device."""

import pytest
from django.test import RequestFactory
from django.urls import reverse

from apps.core.middleware import client_ip

pytestmark = pytest.mark.django_db
PROXY = "10.0.1.5"
PASSWORD = "correct horse battery staple"


def ip(remote, forwarded=None):
    extra = {"HTTP_X_FORWARDED_FOR": forwarded} if forwarded is not None else {}
    return client_ip(RequestFactory().get("/", REMOTE_ADDR=remote, **extra))


def test_the_proxy_s_last_entry_is_the_visitor():
    assert ip(PROXY, "203.0.113.7") == "203.0.113.7"
    assert ip(PROXY, "198.51.100.1, 203.0.113.7") == "203.0.113.7"  # a typed-in first entry is ignored
    assert ip(PROXY) == PROXY  # local copy: no proxy header
    assert ip(PROXY, "not an address") == PROXY


def test_a_public_sender_cannot_choose_its_address():
    assert ip("93.184.216.34", "198.51.100.1") == "93.184.216.34"


def test_five_wrong_passwords_on_one_phone_leave_the_others_alone(client, django_user_model):
    django_user_model.objects.create_user("desk", password=PASSWORD)

    def login(password, device):
        return client.post(reverse("accounts:login"), {"username": "desk", "password": password},
                           REMOTE_ADDR=PROXY, HTTP_X_FORWARDED_FOR=device)

    for _ in range(5):
        login("nope", "203.0.113.7")
    assert login(PASSWORD, "203.0.113.7").status_code == 429
    assert login(PASSWORD, "203.0.113.8").status_code == 302
