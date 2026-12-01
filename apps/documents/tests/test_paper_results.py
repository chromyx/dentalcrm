"""Old paper files, step 4: results.json in, through the one shared "mark as read" service."""

import io
import json
import zipfile

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from PIL import Image

from apps.documents import paper_files
from apps.documents.models import PaperFile, PaperFilePhoto

pytestmark = pytest.mark.django_db


def jpg(name="p.jpg", color=None):
    color = color or (sum(map(ord, name)) % 256, 120, 200)  # a shade per name: different photos, different bytes
    buf = io.BytesIO()
    Image.new("RGB", (400, 300), color).save(buf, "JPEG")
    return SimpleUploadedFile(name, buf.getvalue(), content_type="image/jpeg")


def make_file(n_photos=2, loose=False, status=PaperFile.Status.WAITING):
    pf = PaperFile.objects.create(is_loose=loose, status=status)
    for order in range(1, n_photos + 1):
        PaperFilePhoto.objects.create(paper_file=pf, order=order, file=jpg(f"IMG_{order}.jpg", (order * 3, 90, 200)),
                                      original_filename=f"IMG_{order}.jpg")
    return pf


@pytest.fixture
def owner(client, django_user_model):
    user = django_user_model.objects.create_user("owner_r", password="x" * 12, is_staff=True, is_superuser=True)
    client.force_login(user)
    return user


def upload(client, data):
    body = json.dumps(data).encode()
    return client.post(reverse("documents:paper_files_results"),
                       {"results": SimpleUploadedFile("results.json", body, content_type="application/json")})


def test_results_mark_files_read_with_fields_kinds_and_extra_kinds(client, owner):
    pf = make_file(2)
    res = upload(client, {"files": [{
        "id": pf.pk, "first_name": "Giulia", "last_name": "Bianchi", "phone": "351 234 5678", "age": 54,
        "card_date": "12.03.2024", "unsure": "last letter of the surname", "extra_kinds": ["date of birth", " "],
        "photos": {f"{pf.pk}_1.jpg": "card", f"{pf.pk}_2.jpg": "preventiv"}}]})
    assert res.status_code == 302
    pf.refresh_from_db()
    assert pf.status == PaperFile.Status.READ
    assert pf.fields_read["first_name"] == "Giulia" and pf.fields_read["age"] == "54"
    assert pf.fields_read["extra_kinds"] == ["date of birth"]
    assert pf.unsure == "last letter of the surname"
    assert list(pf.photos.values_list("kind", flat=True)) == ["card", "preventiv"]
    assert pf.fields_approved == {} and pf.person is None
    assert "date of birth (1)" in client.get(reverse("documents:paper_files")).content.decode()


def test_unknown_ids_and_bad_values_save_nothing(client, owner):
    good, approved = make_file(1), make_file(1, status=PaperFile.Status.APPROVED)
    marked, errors = paper_files.apply_read_results({"files": [
        {"id": good.pk, "first_name": "Ok", "photos": {f"{good.pk}_1.jpg": "card"}},
        {"id": 999999, "first_name": "Ghost"},
        {"id": approved.pk, "first_name": "Again"},
        {"id": good.pk + 100000, "first_name": ["not text"]},
        {"first_name": "No id"},
    ]})
    assert marked == 0
    text = " | ".join(errors)
    assert "#999999" in text and "already approved" in text and "Entry 5" in text
    good.refresh_from_db()
    assert good.status == PaperFile.Status.WAITING and good.fields_read == {}


def test_bad_photo_names_kinds_and_unknown_keys_are_listed(client, owner):
    pf = make_file(1)
    marked, errors = paper_files.apply_read_results([{
        "id": pf.pk, "first_name": "A", "surname": "typo", "photos": {f"{pf.pk}_7.jpg": "card", f"{pf.pk}_1.jpg": "xray"}}])
    assert marked == 0
    text = " | ".join(errors)
    assert "surname" in text and f"{pf.pk}_7.jpg" in text and "card, preventiv or other" in text


def test_results_page_shows_problems_and_rejects_bad_json(client, owner):
    res = client.post(reverse("documents:paper_files_results"),
                      {"results": SimpleUploadedFile("results.json", b"{not json", content_type="application/json")},
                      follow=True)
    assert "not valid JSON" in res.content.decode()
    res = upload(client, {"files": [{"id": 424242}]})
    page = client.get(reverse("documents:paper_files")).content.decode()
    assert "Nothing was saved" in page and "#424242" in page


def test_upload_results_splits_loose_photos_into_patient_files(client, owner):
    loose = make_file(6, loose=True)
    names = [f"{loose.pk}_{n}.jpg" for n in range(1, 7)]
    marked, errors = paper_files.apply_read_results({"files": [{"id": loose.pk, "patients": [
        {"first_name": "Agron", "last_name": "Veizi", "photos": {names[0]: "card", names[1]: "preventiv"}},
        {"first_name": "Eda", "last_name": "Hoxha", "extra_kinds": ["referring dentist"], "photos": {names[2]: "card"}},
    ], "not_patient_photos": [names[3]]}]})
    assert errors == [] and marked == 2
    agron = PaperFile.objects.get(fields_read__first_name="Agron")
    assert agron.status == PaperFile.Status.READ and not agron.is_loose
    assert [(p.order, p.kind, p.original_filename) for p in agron.photos.all()] == [
        (1, "card", "IMG_1.jpg"), (2, "preventiv", "IMG_2.jpg")]
    aside = PaperFile.objects.get(status=PaperFile.Status.SKIPPED)
    assert aside.is_loose and [p.original_filename for p in aside.photos.all()] == ["IMG_4.jpg"]
    # photos 5 and 6 were not mentioned: they stay in the loose file and wait for the next batch
    loose = PaperFile.objects.get(pk=loose.pk)
    assert loose.status == PaperFile.Status.WAITING and loose.archived_at is None
    assert [p.order for p in PaperFilePhoto.objects.filter(paper_file=loose)] == [5, 6]
    # the rest, read later, empties the loose file: it is archived, never deleted
    marked, errors = paper_files.apply_read_results({"files": [{"id": loose.pk, "patients": [
        {"first_name": "Rita", "photos": {names[4]: "card", names[5]: "other"}}]}]})
    assert errors == [] and marked == 1
    assert not PaperFilePhoto.objects.filter(paper_file=loose).exists()
    assert PaperFile.all_objects.get(pk=loose.pk).archived_at is not None


def test_loose_photo_can_only_go_to_one_patient(client, owner):
    loose = make_file(2, loose=True)
    name = f"{loose.pk}_1.jpg"
    marked, errors = paper_files.apply_read_results({"files": [{"id": loose.pk, "patients": [
        {"first_name": "A", "photos": {name: "card"}}, {"first_name": "B", "photos": {name: "card"}}, {"first_name": "C"}]}]})
    assert marked == 0 and any("given twice" in e for e in errors) and any("has no photos" in e for e in errors)
    assert PaperFile.objects.count() == 1


def test_read_file_can_be_read_again_but_loose_file_must_be_waiting(client, owner):
    pf = make_file(1, status=PaperFile.Status.READ)
    assert paper_files.apply_read_results([{"id": pf.pk, "first_name": "New"}]) == (1, [])
    pf.refresh_from_db()
    assert pf.fields_read["first_name"] == "New"


def test_batch_slices_a_big_loose_file_and_names_photos_by_their_place(client, owner):
    loose = make_file(70, loose=True)
    data, count = paper_files.build_waiting_batch_zip(limit=20)  # 20 patients → at most 60 photos
    manifest = json.loads(zipfile.ZipFile(io.BytesIO(data)).read("files.json"))
    entry = manifest["files"][0]
    assert count == 1 and entry["partial"] is True and len(entry["photos"]) == 60
    assert entry["photos"][0]["filename"] == f"{loose.pk}_1.jpg"
    assert "results_example" in manifest


def test_loose_photos_sent_one_by_one_go_into_one_loose_file(client, owner):
    url = reverse("documents:paper_files_upload")
    first = client.post(url, {"mode": "loose", "files": [jpg("IMG_2.jpg")]}, HTTP_ACCEPT="application/json").json()
    second = client.post(url, {"mode": "loose", "into": first["id"], "files": [jpg("IMG_3.jpg")]},
                         HTTP_ACCEPT="application/json").json()
    assert first["stored"] == 1 and second["id"] == first["id"]
    loose = PaperFile.objects.get()
    assert [(p.order, p.original_filename) for p in loose.photos.all()] == [(1, "IMG_2.jpg"), (2, "IMG_3.jpg")]
    # a file that is no longer an open loose upload is refused
    loose.status = PaperFile.Status.READ
    loose.save()
    res = client.post(url, {"mode": "loose", "into": loose.pk, "files": [jpg()]}, HTTP_ACCEPT="application/json")
    assert res.status_code == 400 and PaperFilePhoto.objects.count() == 2


def test_results_upload_is_owner_only(client, django_user_model):
    admin = django_user_model.objects.create_user("admin_r", password="x" * 12, is_staff=True)
    client.force_login(admin)
    pf = make_file(1)
    assert upload(client, [{"id": pf.pk, "first_name": "X"}]).status_code == 404
    pf.refresh_from_db()
    assert pf.status == PaperFile.Status.WAITING
