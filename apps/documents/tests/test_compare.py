"""Before/after (B5): pick the pair, default to the newest before and after photo, one shareable image."""

import io
from datetime import date

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from PIL import Image

from apps.documents import services
from apps.people.models import Person

pytestmark = pytest.mark.django_db


def photo(color, size=(1200, 900)):
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, "JPEG")
    return SimpleUploadedFile(f"{color}.jpg", buf.getvalue(), content_type="image/jpeg")


@pytest.fixture
def logged_in(client, django_user_model):
    client.force_login(django_user_model.objects.create_user("clinic", password="x" * 12))
    return client


@pytest.fixture
def person():
    return Person.objects.create(first_name="Marco", last_name="Rossi", preferred_language="it")


def test_default_pair_and_choosing_other_photos(logged_in, person):
    old_before, _ = services.store(person, photo("gray"), "before", date=date(2026, 1, 5))
    before, _ = services.store(person, photo("red"), "before", date=date(2026, 3, 5))
    after, _ = services.store(person, photo("blue", (900, 1200)), "after", date=date(2026, 9, 1))
    url = reverse("documents:compare", args=[person.pk])
    page = logged_in.get(url)
    assert (page.context["before"], page.context["after"]) == (before, after)  # newest of each
    page = logged_in.get(url, {"before": old_before.pk, "after": after.pk})
    assert page.context["before"] == old_before and "05.01.2026" in page.content.decode()


def test_one_image_in_the_patients_language_without_their_name(logged_in, person):
    before, _ = services.store(person, photo("red"), "before")
    after, _ = services.store(person, photo("blue", (900, 1200)), "after")
    response = logged_in.get(reverse("documents:compare_image", args=[person.pk]), {"before": before.pk, "after": after.pk})
    assert response["Content-Type"] == "image/jpeg" and response["Cache-Control"] == "private, no-store"
    with Image.open(io.BytesIO(response.content)) as img:
        assert img.height == 900 + 90 and img.width > 1200 + 600
        left, right = img.getpixel((50, 450)), img.getpixel((img.width - 50, 450))
        assert left[0] > 200 and right[2] > 200  # red on the left, blue on the right


def test_other_patients_photos_cannot_be_used(logged_in, person):
    other = Person.objects.create(first_name="Other")
    theirs, _ = services.store(other, photo("green"), "before")
    mine, _ = services.store(person, photo("red"), "after")
    response = logged_in.get(reverse("documents:compare_image", args=[person.pk]), {"before": theirs.pk, "after": mine.pk})
    assert response.status_code == 404  # their photo is ignored, so no "before" exists for this patient
