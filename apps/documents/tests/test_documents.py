"""Patient folders (B4): photos and PDFs checked by content, originals untouched, previews, privacy, duplicates."""

import hashlib
import io
from datetime import date

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.urls import reverse
from PIL import Image

from apps.core.storage import private_storage
from apps.documents import services
from apps.documents.models import Document
from apps.people.models import Person
from apps.visits.models import Visit

pytestmark = pytest.mark.django_db


def photo(name="IMG_0001.jpg", color="white", size=(2000, 1500), exif_date=None, fmt="JPEG"):
    img = Image.new("RGB", size, color)
    buf = io.BytesIO()
    kwargs = {}
    if exif_date:
        exif = Image.Exif()
        exif[306] = exif_date
        kwargs["exif"] = exif
    img.save(buf, fmt, **kwargs)
    return SimpleUploadedFile(name, buf.getvalue(), content_type="image/jpeg")


def pdf_file(name="consent.pdf"):
    return SimpleUploadedFile(name, b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF", content_type="application/pdf")


@pytest.fixture
def person():
    return Person.objects.create(first_name="Marta", last_name="Morales")


@pytest.fixture
def logged_in(client, django_user_model):
    client.force_login(django_user_model.objects.create_user("clinic", password="x" * 12))
    return client


def test_original_kept_byte_for_byte_with_a_separate_preview(person):
    upload = photo(exif_date="2026:10:20 10:15:00")
    original = upload.read()
    upload.seek(0)
    doc, created = services.store(person, upload, "before")
    assert created and doc.content_type == "image/jpeg" and doc.taken_on == date(2026, 10, 20)
    with doc.file.open("rb") as f:
        assert f.read() == original and doc.sha256 == hashlib.sha256(original).hexdigest()
    with Image.open(doc.thumbnail.open("rb")) as preview:
        assert max(preview.size) == services.PREVIEW_SIDE
    assert "Marta" not in doc.file.name and doc.original_filename == "IMG_0001.jpg"


def test_same_file_twice_is_stored_once(person):
    services.store(person, photo(), "before")
    doc, created = services.store(person, photo(), "after")
    assert not created and Document.objects.count() == 1


def test_pdf_accepted_and_fake_files_refused(person):
    doc, _ = services.store(person, pdf_file(), "consent")
    assert doc.is_pdf and not doc.thumbnail
    with pytest.raises(Exception):
        services.store(person, SimpleUploadedFile("x.jpg", b"MZ\x90\x00 not an image"), "before")
    with pytest.raises(Exception):
        services.store(person, photo(), "nonsense-folder")


def test_batch_upload_screen_and_private_serving(logged_in, client, person):
    visit = Visit.objects.create(person=person, number=1)
    response = logged_in.post(reverse("documents:upload", args=[person.pk]), {
        "folder": "xray", "visit": visit.pk, "notes": "OPT", "date": "2026-10-01",
        "files": [photo("a.jpg", "red"), photo("b.png", "blue", fmt="PNG"), pdf_file()],
    })
    assert response.status_code == 302 and response.url.endswith("folder=xray")
    docs = Document.objects.filter(folder="xray")
    assert docs.count() == 3 and {d.visit_id for d in docs} == {visit.pk} and {d.taken_on for d in docs} == {date(2026, 10, 1)}
    doc = docs.exclude(thumbnail="").first()
    original = logged_in.get(reverse("documents:original", args=[doc.pk]))
    assert original.status_code == 200 and original["Cache-Control"] == "private, no-store"
    tab = logged_in.get(reverse("people:detail", args=[person.pk]) + "?tab=documents&folder=xray").content.decode()
    assert reverse("documents:preview", args=[doc.pk]) in tab
    logged_in.logout()
    assert client.get(reverse("documents:original", args=[doc.pk])).status_code == 302  # login required


def test_fetch_upload_reports_errors_as_json(logged_in, person):
    response = logged_in.post(reverse("documents:upload", args=[person.pk]),
                              {"folder": "other", "files": [SimpleUploadedFile("virus.exe", b"MZ\x90\x00")]},
                              headers={"X-Requested-With": "fetch"})
    assert response.status_code == 400 and response.json()["stored"] == 0 and "virus.exe" in response.json()["errors"][0]


def test_generated_documents_appear_in_their_folders(logged_in, person):
    from decimal import Decimal

    from apps.finance.models import Expense

    Visit.objects.create(person=person, number=1, status="done", date=date(2026, 10, 2))
    Expense.objects.create(person=person, category="flight", amount=Decimal("100"),
                           receipt=private_storage().save("expenses/r.pdf", io.BytesIO(b"%PDF-1.4")))
    counts = {f["key"]: f["count"] for f in services.folders(person)}
    assert counts["reports"] == 1 and counts["payments"] == 1
    tab = logged_in.get(reverse("people:detail", args=[person.pk]) + "?tab=documents&folder=reports").content.decode()
    assert reverse("visits:pdf", args=[Visit.objects.get().pk]) in tab


def test_move_folder_and_archive(logged_in, person):
    doc, _ = services.store(person, photo(), "other")
    logged_in.post(reverse("documents:detail", args=[doc.pk]), {"folder": "after", "taken_on": "", "visit": "", "notes": "6 months"})
    doc.refresh_from_db()
    assert (doc.folder, doc.notes) == ("after", "6 months")
    logged_in.post(reverse("documents:archive", args=[doc.pk]))
    assert not Document.objects.exists() and private_storage().exists(doc.file.name)  # archived, file kept


def test_purging_sample_documents_removes_their_files():
    sample = Person.objects.create(first_name="Sample", is_sample=True)
    doc, _ = services.store(sample, photo(), "before")
    names = [doc.file.name, doc.thumbnail.name]
    call_command("purge_sample_data", "--yes")
    assert not Document.all_objects.exists() and not any(private_storage().exists(n) for n in names)


def test_iphone_heic_photo_gets_a_jpeg_preview(person):
    import pillow_heif

    buf = io.BytesIO()
    pillow_heif.from_pillow(Image.new("RGB", (1600, 1200), "teal")).save(buf, quality=60)
    doc, _ = services.store(person, SimpleUploadedFile("IMG_4242.HEIC", buf.getvalue()), "before")
    assert doc.content_type == "image/jpeg" and doc.file.name.endswith(".jpg")  # stored as JPEG every browser opens
    with Image.open(doc.thumbnail.open("rb")) as preview:
        assert preview.format == "JPEG"


def _camera_jpeg(name):
    """A noisy 12-megapixel camera JPEG, like a real photo (a plain colour would compress to nothing)."""
    import os

    buf = io.BytesIO()
    Image.frombytes("RGB", (4032, 3024), os.urandom(4032 * 3024 * 3)).save(buf, "JPEG", quality=97)
    return buf.getvalue()


def test_photos_are_stored_lighter_but_xrays_exactly(person):
    original = _camera_jpeg("IMG_9.jpg")
    doc, _ = services.store(person, SimpleUploadedFile("IMG_9.jpg", original), "before")
    assert doc.content_type == "image/jpeg" and doc.size < len(original) / 2
    with Image.open(doc.file.open("rb")) as img:
        assert max(img.size) == 2560 and "GPSInfo" not in img.getexif()
    again, created = services.store(person, SimpleUploadedFile("copy.jpg", original), "after")
    assert not created and again.pk == doc.pk  # the same photo sent twice is still recognised

    scan = photo("OPG.png", color="gray", size=(4032, 3024), fmt="PNG")
    scan_bytes = scan.read()
    scan.seek(0)
    xray, _ = services.store(person, scan, "xray")
    assert xray.content_type == "image/png" and xray.file.open("rb").read() == scan_bytes  # X-rays kept exactly


def test_a_scan_sent_as_a_link_is_saved_in_xrays(client, django_user_model, person):
    from django.urls import reverse

    client.force_login(django_user_model.objects.create_user("clinic", password="x" * 12, is_staff=True))
    url = reverse("documents:add_link", args=[person.pk])
    client.post(url, {"url": "https://scans.example.com/view/abc123", "title": "CBCT 26.10", "folder": "xray"})
    doc = person.documents.get()
    assert (doc.folder, doc.link, doc.original_filename, doc.is_link) == ("xray", "https://scans.example.com/view/abc123", "CBCT 26.10", True)
    client.post(url, {"url": "https://scans.example.com/view/abc123", "folder": "xray"})
    assert person.documents.count() == 1  # the same link twice is kept once
    client.post(url, {"url": "javascript:alert(1)", "folder": "xray"})
    assert person.documents.count() == 1  # only real web addresses
    page = client.get(reverse("documents:detail", args=[doc.pk])).content.decode()
    assert 'href="https://scans.example.com/view/abc123"' in page and 'rel="noopener noreferrer"' in page
    tab = client.get(reverse("people:detail", args=[person.pk]), {"tab": "documents", "folder": "xray"}).content.decode()
    assert "scans.example.com" in tab
