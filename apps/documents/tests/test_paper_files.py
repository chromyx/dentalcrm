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
