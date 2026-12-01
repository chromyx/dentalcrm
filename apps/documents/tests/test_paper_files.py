"""Tests for PaperFile and PaperFilePhoto models (step 1 of PLAN_PAPER_FILES.md)."""

import pytest
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile

from apps.audit.models import AuditLog
from apps.core.storage import private_storage
from apps.documents.models import PaperFile, PaperFilePhoto
from apps.people.models import Person

pytestmark = pytest.mark.django_db


def test_paper_file_defaults_and_independent_json_dicts():
    a = PaperFile.objects.create()
    b = PaperFile.objects.create()

    assert a.status == PaperFile.Status.WAITING
    assert a.fields_read == {}
    assert a.fields_approved == {}
    assert a.unsure == ""
    assert a.person is None
    assert a.created_at is not None
    assert a.updated_at is not None

    a.fields_read["name"] = "Mario Rossi"
    a.save()
    b.refresh_from_db()
    assert b.fields_read == {}


def test_paper_file_statuses_and_person_link():
    person = Person.objects.create(first_name="Eda", last_name="Krasniqi")
    pf = PaperFile.objects.create(
        status=PaperFile.Status.READ,
        fields_read={"first_name": "Eda", "last_name": "Krasniqi"},
        unsure="phone last digit",
    )
    pf.status = PaperFile.Status.APPROVED
    pf.fields_approved = {"first_name": "Eda", "last_name": "Krasniqi"}
    pf.person = person
    pf.save()

    pf.refresh_from_db()
    assert pf.status == PaperFile.Status.APPROVED
    assert pf.person == person
    assert list(person.paper_files.all()) == [pf]


def test_paper_file_photo_private_storage_kinds_and_order():
    pf = PaperFile.objects.create()
    p2 = PaperFilePhoto.objects.create(
        paper_file=pf,
        file=SimpleUploadedFile("prev.jpg", b"preventiv-bytes", content_type="image/jpeg"),
        order=2,
        kind=PaperFilePhoto.Kind.PREVENTIV,
        original_filename="prev.jpg",
    )
    p1 = PaperFilePhoto.objects.create(
        paper_file=pf,
        file=SimpleUploadedFile("card.jpg", b"card-bytes", content_type="image/jpeg"),
        order=1,
        kind=PaperFilePhoto.Kind.CARD,
        original_filename="card.jpg",
    )
    p3 = PaperFilePhoto.objects.create(
        paper_file=pf,
        file=SimpleUploadedFile("extra.jpg", b"other-bytes", content_type="image/jpeg"),
        order=3,
        kind=PaperFilePhoto.Kind.OTHER,
        original_filename="extra.jpg",
    )

    assert list(pf.photos.all()) == [p1, p2, p3]
    assert p1.file.storage == private_storage()
    assert p1.file.name.startswith("paper_files/")
    assert p3.kind == PaperFilePhoto.Kind.OTHER


def test_paper_file_and_photo_are_archived_not_deleted():
    pf = PaperFile.objects.create()
    photo = PaperFilePhoto.objects.create(
        paper_file=pf,
        file=SimpleUploadedFile("card.jpg", b"card-bytes", content_type="image/jpeg"),
        order=1,
    )

    with pytest.raises(ValidationError):
        pf.delete()
    with pytest.raises(ValidationError):
        photo.delete()

    photo.archive()
    assert PaperFilePhoto.objects.count() == 0
    assert PaperFilePhoto.all_objects.count() == 1
    photo.restore()
    assert PaperFilePhoto.objects.count() == 1

    pf.archive()
    assert PaperFile.objects.count() == 0
    assert PaperFile.all_objects.count() == 1


def test_paper_file_and_photo_are_audited():
    pf = PaperFile.objects.create(unsure="date unclear")
    photo = PaperFilePhoto.objects.create(
        paper_file=pf,
        file=SimpleUploadedFile("card.jpg", b"card-bytes", content_type="image/jpeg"),
        order=1,
        kind=PaperFilePhoto.Kind.CARD,
    )

    pf_ct = ContentType.objects.get_for_model(PaperFile)
    photo_ct = ContentType.objects.get_for_model(PaperFilePhoto)
    assert AuditLog.objects.filter(content_type=pf_ct, object_id=str(pf.pk)).exists()
    assert AuditLog.objects.filter(content_type=photo_ct, object_id=str(photo.pk)).exists()


def _make_jpg(name="card.jpg", color=None):
    import io
    from PIL import Image

    color = color or (sum(map(ord, name)) % 256, 120, 200)  # a shade per name: different photos, different bytes
    buf = io.BytesIO()
    Image.new("RGB", (400, 300), color).save(buf, "JPEG")
    return SimpleUploadedFile(name, buf.getvalue(), content_type="image/jpeg")


def test_paper_files_page_is_owner_only(client, django_user_model):
    from django.urls import reverse

    staff = django_user_model.objects.create_user("staff_pf", password="x" * 12)
    admin = django_user_model.objects.create_user("admin_pf", password="x" * 12, is_staff=True)
    owner = django_user_model.objects.create_user("owner_pf", password="x" * 12, is_staff=True, is_superuser=True)

    url = reverse("documents:paper_files")
    for user in (staff, admin):
        client.force_login(user)
        assert client.get(url).status_code == 404
        assert client.post(reverse("documents:paper_files_upload"), {"mode": "patient"}).status_code == 404

    client.force_login(owner)
    assert client.get(url).status_code == 200
    assert "Old paper files" in client.get(reverse("core:settings")).content.decode()


def test_upload_patient_file_and_loose_photos(client, django_user_model):
    from django.urls import reverse

    owner = django_user_model.objects.create_user("owner_up", password="x" * 12, is_staff=True, is_superuser=True)
    client.force_login(owner)

    # New patient file (2 photos -> 1 PaperFile with 2 PaperFilePhotos)
    res = client.post(
        reverse("documents:paper_files_upload"),
        {"mode": "patient", "files": [_make_jpg("p1.jpg"), _make_jpg("p2.jpg")]},
    )
    assert res.status_code == 302
    pf = PaperFile.objects.get(is_loose=False)
    assert pf.photos.count() == 2
    assert pf.status == PaperFile.Status.WAITING

    # Loose photos bulk upload
    res = client.post(
        reverse("documents:paper_files_upload"),
        {"mode": "loose", "files": [_make_jpg("b.jpg"), _make_jpg("a.jpg")]},
    )
    assert res.status_code == 302
    loose = PaperFile.objects.get(is_loose=True)
    assert [p.original_filename for p in loose.photos.all()] == ["a.jpg", "b.jpg"]

    # Private photo serving requires owner
    photo_url = reverse("documents:paper_file_photo", args=[pf.photos.first().pk])
    assert client.get(photo_url).status_code == 200


def test_paper_files_status_filter_and_extra_kinds_summary(client, django_user_model):
    from django.urls import reverse

    owner = django_user_model.objects.create_user("owner_f", password="x" * 12, is_staff=True, is_superuser=True)
    client.force_login(owner)

    w = PaperFile.objects.create(status=PaperFile.Status.WAITING)
    r = PaperFile.objects.create(
        status=PaperFile.Status.READ,
        fields_read={"first_name": "Giulia", "last_name": "Bianchi", "extra_kinds": ["date of birth", "referring dentist"]},
    )
    PaperFile.objects.create(
        status=PaperFile.Status.APPROVED,
        fields_read={"extra_kinds": ["date of birth"]},
    )

    body = client.get(reverse("documents:paper_files")).content.decode()
    assert "date of birth (2)" in body
    assert "referring dentist (1)" in body

    filtered = client.get(reverse("documents:paper_files"), {"status": "read"}).content.decode()
    assert f"#{r.pk}" in filtered
    assert f"#{w.pk}" not in filtered


def test_download_batch_zip_contains_only_waiting_resized_photos(client, django_user_model):
    import io
    import json
    import zipfile
    from django.urls import reverse
    from PIL import Image

    staff = django_user_model.objects.create_user("staff_b", password="x" * 12)
    client.force_login(staff)
    assert client.get(reverse("documents:paper_files_batch")).status_code == 404

    owner = django_user_model.objects.create_user("owner_b", password="x" * 12, is_staff=True, is_superuser=True)
    client.force_login(owner)

    # Empty queue redirects with message
    empty_res = client.get(reverse("documents:paper_files_batch"))
    assert empty_res.status_code == 302

    # Waiting file with large photo + already-read file (must be excluded)
    waiting = PaperFile.objects.create(status=PaperFile.Status.WAITING)
    big_buf = io.BytesIO()
    Image.new("RGB", (2400, 1800), "blue").save(big_buf, "JPEG")
    PaperFilePhoto.objects.create(
        paper_file=waiting,
        file=SimpleUploadedFile("big.jpg", big_buf.getvalue(), content_type="image/jpeg"),
        order=1,
    )
    already_read = PaperFile.objects.create(
        status=PaperFile.Status.READ,
        fields_read={"first_name": "Secret", "last_name": "Patient"},
    )
    PaperFilePhoto.objects.create(
        paper_file=already_read,
        file=_make_jpg("read.jpg"),
        order=1,
    )

    res = client.get(reverse("documents:paper_files_batch"), {"size": "20"})
    assert res.status_code == 200
    assert res["Content-Type"] == "application/zip"

    zf = zipfile.ZipFile(io.BytesIO(res.content))
    names = set(zf.namelist())
    expected_photo = f"{waiting.pk}_1.jpg"
    assert names == {expected_photo, "files.json"}

    with Image.open(io.BytesIO(zf.read(expected_photo))) as img:
        assert max(img.size) == 1400

    manifest = json.loads(zf.read("files.json"))
    assert len(manifest["files"]) == 1
    assert manifest["files"][0]["id"] == waiting.pk
    assert manifest["files"][0]["photos"][0]["filename"] == expected_photo
    assert "Secret" not in res.content.decode("latin1")

    waiting.refresh_from_db()
    assert waiting.status == PaperFile.Status.WAITING


def test_the_same_photo_is_uploaded_only_once(client, django_user_model):
    from apps.documents.paper_files import store_paper_file_uploads

    first, errors = store_paper_file_uploads([_make_jpg("a.jpg", "white")], loose=True)
    assert errors == [] and first.photos.count() == 1
    again, errors = store_paper_file_uploads([_make_jpg("a copy.jpg", "white"), _make_jpg("b.jpg", "black"),
                                              _make_jpg("b again.jpg", "black")], loose=True)
    assert again.photos.count() == 1 and len(errors) == 2
    assert f"paper file #{first.pk}" in errors[0]
