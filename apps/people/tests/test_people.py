import io

import pytest
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.urls import reverse
from PIL import Image

from apps.audit.models import AuditLog
from apps.core.models import Tag
from apps.people import services
from apps.people.models import Lead, LeadSource, Note, PatientProfile, Person

pytestmark = pytest.mark.django_db


@pytest.fixture
def logged_in(client, django_user_model):
    client.force_login(django_user_model.objects.create_user("clinic", password="x" * 12, is_staff=True))
    return client


def image_upload(fmt="JPEG", size=(1600, 1200), name="photo.jpg"):
    buf = io.BytesIO()
    Image.new("RGB", size, "#336699").save(buf, fmt)
    return SimpleUploadedFile(name, buf.getvalue(), content_type="image/jpeg")


class TestPhoneAndNames:
    @pytest.mark.parametrize("raw,expected", [
        ("+39 345 123 4567", "+393451234567"),
        ("345 123 4567", "+393451234567"),        # clinic default country IT
        ("0039 345 1234567", "+393451234567"),
        ("+355 69 123 4567", "+355691234567"),
        ("", ""),
    ])
    def test_normalize_phone(self, raw, expected):
        assert services.normalize_phone(raw) == expected

    @pytest.mark.parametrize("raw", ["hello", "+39 12"])
    def test_bad_phone_rejected(self, raw):
        with pytest.raises(ValidationError):
            services.normalize_phone(raw)

    @pytest.mark.parametrize("handle,first,last,username", [
        ("marco.rossi_92", "Marco", "Rossi", True),
        ("giulia_b", "Giulia", "B", True),
        ("Luca Bianchi", "Luca", "Bianchi", False),
        ("anna", "Anna", "", True),
        ("", "", "", False),
    ])
    def test_name_from_handle(self, handle, first, last, username):
        assert services.name_from_handle(handle) == (first, last, username)


class TestLeadToPatient:
    def test_create_lead_from_facebook_username(self, logged_in):
        source = LeadSource.objects.get(name="Facebook ad")
        response = logged_in.post(reverse("people:lead_create"), {
            "name": "marco.rossi_92", "phone": "345 123 4567", "source": source.pk,
            "campaign_name": "Implants Italy", "received_at": "2026-10-25T10:00",
        })
        person = Person.objects.get()
        assert response.status_code == 302
        assert (person.first_name, person.social_handle, person.phone) == ("", "marco.rossi_92", "+393451234567")
        assert Lead.objects.get().campaign_name == "Implants Italy"

    def test_convert_prefills_name_warns_and_keeps_same_person(self, logged_in):
        person = Person.objects.create(social_handle="marco.rossi_92", phone="+393451234567")
        Note.objects.create(person=person, text="called once")
        person.tags.add(Tag.get_or_create_by_name("Implants"))
        lead = Lead.objects.create(person=person, campaign_name="Implants Italy")
        page = logged_in.get(reverse("people:lead_convert", args=[lead.pk])).content.decode()
        assert 'value="Marco"' in page and 'value="Rossi"' in page and "looks like a Facebook username" in page

        logged_in.post(reverse("people:lead_convert", args=[lead.pk]), {"first_name": "Marco", "last_name": "Rossi"})
        person.refresh_from_db()
        lead.refresh_from_db()
        assert Person.objects.count() == 1  # no duplicate person
        assert person.is_patient and person.patient.converted_from_lead == lead
        assert lead.converted_at is not None
        assert list(person.person_notes.values_list("text", flat=True)) == ["called once"]
        assert list(person.tags.values_list("name", flat=True)) == ["Implants"]
        assert person.social_handle == "marco.rossi_92"  # kept for reference

    def test_converting_twice_is_refused(self):
        lead = Lead.objects.create(person=Person.objects.create(first_name="A", last_name="B"))
        services.convert_lead(lead, "A", "B")
        with pytest.raises(ValidationError):
            services.convert_lead(lead, "A", "B")
        assert PatientProfile.objects.count() == 1


class TestPatients:
    def test_create_patient_with_photo_and_tags(self, logged_in):
        response = logged_in.post(reverse("people:patient_create"), {
            "first_name": "Maria", "last_name": "Rossi", "phone": "+39 345 000 1111",
            "preferred_language": "it", "photo": image_upload(), "new_tags": "Implants, VIP , implants",
        })
        person = Person.objects.get()
        assert response.status_code == 302 and person.is_patient
        assert sorted(person.tags.values_list("name", flat=True)) == ["Implants", "VIP"]
        with Image.open(person.photo.open()) as img:  # stored as a small JPEG
            assert img.format == "JPEG" and max(img.size) <= 800
        photo = logged_in.get(reverse("people:photo", args=[person.pk]))
        assert photo.status_code == 200

    def test_iphone_heic_photo_is_accepted(self, logged_in):
        from pillow_heif import register_heif_opener
        register_heif_opener()
        upload = image_upload(fmt="HEIF", size=(400, 300), name="IMG_0001.HEIC")
        logged_in.post(reverse("people:patient_create"), {
            "first_name": "A", "last_name": "B", "preferred_language": "en", "photo": upload,
        })
        assert Person.objects.get().photo.name.endswith(".jpg")

    def test_fake_photo_rejected(self, logged_in):
        response = logged_in.post(reverse("people:patient_create"), {
            "first_name": "A", "last_name": "B", "preferred_language": "en",
            "photo": SimpleUploadedFile("x.jpg", b"not an image"),
        })
        assert response.status_code == 200 and not Person.objects.exists()

    def test_patient_needs_first_and_last_name(self, logged_in):
        response = logged_in.post(reverse("people:patient_create"), {"first_name": "Only", "preferred_language": "en"})
        assert response.status_code == 200 and not Person.objects.exists()

    def test_duplicate_warning_hides_people_the_login_may_not_see(self, client, django_user_model):
        Person.objects.create(first_name="Hidden", last_name="Lead", phone="+355691112222", owner_only=True)
        client.force_login(django_user_model.objects.create_user("desk", password="x" * 12))
        data = {"first_name": "A", "last_name": "B", "phone": "069 111 2222", "preferred_language": "sq"}
        page = client.post(reverse("people:patient_create"), data).content.decode()
        assert "class=\"error\"" in page and "Hidden" not in page and Person.objects.count() == 1

    def test_duplicate_warning_then_create_anyway(self, logged_in):
        existing = Person.objects.create(first_name="Maria", last_name="Rossi", phone="+393450001111")
        data = {"first_name": "M", "last_name": "R", "phone": "345 000 1111", "preferred_language": "it"}
        page = logged_in.post(reverse("people:patient_create"), data).content.decode()
        assert "Possible duplicate" in page and reverse("people:detail", args=[existing.pk]) in page
        assert Person.objects.count() == 1
        logged_in.post(reverse("people:patient_create"), {**data, "confirm_duplicate": "on"})
        assert Person.objects.count() == 2

    def test_duplicate_found_by_email_ignoring_case(self):
        Person.objects.create(email="Maria@Example.com")
        assert services.find_duplicates(email="maria@example.com").count() == 1

    def test_edit_replaces_photo_and_removes_old_file(self, logged_in):
        logged_in.post(reverse("people:patient_create"), {"first_name": "A", "last_name": "B", "preferred_language": "en", "photo": image_upload()})
        person = Person.objects.get()
        old = person.photo.name
        logged_in.post(reverse("people:edit", args=[person.pk]), {
            "first_name": "A", "last_name": "B", "preferred_language": "en", "photo": image_upload(size=(50, 50)),
        })
        person.refresh_from_db()
        assert person.photo.name != old and not person.photo.storage.exists(old)

    def test_quick_tags_add_and_remove_are_audited(self, logged_in):
        person = Person.objects.create(first_name="A")
        logged_in.post(reverse("people:tags", args=[person.pk]), {"add": "Second visit"})
        tag = Tag.objects.get(name="Second visit")
        logged_in.post(reverse("people:tags", args=[person.pk]), {"remove": tag.pk})
        assert not person.tags.exists()
        changes = list(AuditLog.objects.filter(object_id=str(person.pk), changes__has_key="tags").values_list("changes", flat=True))
        assert {"tags": [None, "Second visit"]} in changes and {"tags": ["Second visit", None]} in changes

    def test_archive_and_restore_keep_everything(self, logged_in):
        person = Person.objects.create(first_name="A", last_name="B")
        services.make_patient(person)
        logged_in.post(reverse("people:archive", args=[person.pk]))
        assert not Person.objects.filter(pk=person.pk).exists()
        assert reverse("people:detail", args=[person.pk]) not in logged_in.get(reverse("people:patient_list")).content.decode()
        logged_in.post(reverse("people:archive", args=[person.pk]), {"restore": "1"})
        assert Person.objects.get(pk=person.pk).is_patient


class TestLists:
    def test_search_by_name_phone_and_filter_by_tag(self, logged_in):
        a = Person.objects.create(first_name="Maria", last_name="Rossi", phone="+393451234567")
        b = Person.objects.create(first_name="Luca", last_name="Bianchi", email="luca@example.com")
        for p in (a, b):
            services.make_patient(p)
        b.tags.add(Tag.get_or_create_by_name("VIP"))
        url = reverse("people:patient_list")
        assert "Maria" in logged_in.get(url, {"q": "rossi"}).content.decode()
        assert "Luca" not in logged_in.get(url, {"q": "rossi"}).content.decode()
        assert "Maria" in logged_in.get(url, {"q": "1234567"}).content.decode()
        assert "Luca" in logged_in.get(url, {"q": "luca@ex"}).content.decode()
        html = logged_in.get(url, {"tag": Tag.objects.get(name="VIP").pk}).content.decode()
        assert "Luca" in html and "Maria" not in html

    def test_lead_list_hides_converted_by_default(self, logged_in):
        open_lead = Lead.objects.create(person=Person.objects.create(social_handle="open.one"))
        done = Lead.objects.create(person=Person.objects.create(first_name="Done", last_name="X"))
        services.convert_lead(done, "Done", "X")
        html = logged_in.get(reverse("people:lead_list")).content.decode()
        assert "open.one" in html and "Done X" not in html
        assert "Done X" in logged_in.get(reverse("people:lead_list"), {"status": "converted"}).content.decode()
        assert open_lead.person.display_name == "open.one"

    def test_lead_rows_have_whatsapp_and_log_contact(self, logged_in):
        lead = Lead.objects.create(person=Person.objects.create(first_name="Wa", last_name="Phone", phone="+393331234567"))
        html = logged_in.get(reverse("people:lead_list"), {"status": "open", "source": ""}).content.decode()
        assert lead.person.whatsapp_url in html
        assert reverse("people:log_contact", args=[lead.person_id]) + "?next=/leads/%3Fstatus%3Dopen" in html  # back to the same list

    def test_lists_paginate(self, logged_in):
        for i in range(30):
            services.make_patient(Person.objects.create(first_name=f"P{i:02}", last_name="X"))
        assert b"Page 2 of 2" in logged_in.get(reverse("people:patient_list"), {"page": 2}).content


class TestSampleData:
    def test_load_twice_then_purge(self):
        call_command("load_sample_data")
        call_command("load_sample_data")
        assert Person.objects.filter(is_sample=True).count() == 7
        assert Lead.objects.count() == 4 and PatientProfile.objects.count() == 3
        real = Person.objects.create(first_name="Real", last_name="Patient")
        call_command("purge_sample_data", "--yes")
        assert list(Person.all_objects.all()) == [real]
        assert not Lead.all_objects.exists() and not PatientProfile.all_objects.exists()

    def test_sample_records_are_labelled(self, logged_in):
        call_command("load_sample_data")
        assert "SAMPLE" in logged_in.get(reverse("people:patient_list")).content.decode()


class TestPatientFile:
    def test_every_tab_opens(self, logged_in):
        from apps.people.views import TABS
        person = Person.objects.create(first_name="A", last_name="B")
        Lead.objects.create(person=person, campaign_name="Promo")
        for key, _label, _step in TABS:
            response = logged_in.get(reverse("people:detail", args=[person.pk]), {"tab": key})
            assert response.status_code == 200, key
        assert logged_in.get(reverse("people:detail", args=[person.pk]), {"tab": "bogus"}).status_code == 200

    def test_six_tabs_and_old_links_still_work(self, logged_in):
        from apps.people.views import TABS
        person = Person.objects.create(first_name="A")
        Lead.objects.create(person=person, campaign_name="Promo Bari")
        assert [key for key, _l, _s in TABS] == ["overview", "preventivs", "visits", "money", "documents", "details"]
        html = logged_in.get(reverse("people:detail", args=[person.pk]), {"tab": "lead"}).content.decode()
        assert "Promo Bari" in html and "Full history of changes" in html  # lead and campaign now inside Details
        assert logged_in.get(reverse("people:detail", args=[person.pk]), {"tab": "history"}).status_code == 200

    def test_add_note_from_any_tab_pin_and_it_shows_first(self, logged_in):
        person = Person.objects.create(first_name="A")
        url = reverse("people:note_add", args=[person.pk])
        logged_in.post(url, {"text": "Called, decides Friday", "tab": "details"})
        response = logged_in.post(url, {"text": "Allergic to penicillin", "pinned": "on", "tab": "overview"})
        assert response.url.endswith("?tab=overview#timeline")
        notes = list(Note.objects.filter(person=person).values_list("text", flat=True))
        assert notes == ["Allergic to penicillin", "Called, decides Friday"]  # pinned first
        for tab in ("overview", "details", "lead"):  # notes panel on every tab
            html = logged_in.get(reverse("people:detail", args=[person.pk]), {"tab": tab}).content.decode()
            assert "Allergic to penicillin" in html

    def test_empty_note_is_not_saved(self, logged_in):
        person = Person.objects.create(first_name="A")
        logged_in.post(reverse("people:note_add", args=[person.pk]), {"text": "  "})
        assert not Note.objects.exists()

    def test_edit_pin_archive_note_not_in_the_history_of_changes(self, logged_in):
        person = Person.objects.create(first_name="A")
        note = Note.objects.create(person=person, text="first text")
        logged_in.post(reverse("people:note_edit", args=[note.pk]), {"text": "corrected text"})
        logged_in.post(reverse("people:note_pin", args=[note.pk]))
        note.refresh_from_db()
        assert note.text == "corrected text" and note.pinned
        logged_in.post(reverse("people:note_archive", args=[note.pk]))
        assert not Note.objects.exists() and Note.all_objects.filter(pk=note.pk).exists()
        logged = str(list(AuditLog.objects.filter(object_id=str(note.pk)).values_list("changes", flat=True)))
        assert "first text" not in logged and "corrected text" not in logged  # notes are not history (2026-10-28)

    def test_panel_shows_pinned_notes_and_timeline_has_all_with_pin_and_edit(self, logged_in):
        person = Person.objects.create(first_name="A")
        pinned = Note.objects.create(person=person, text="allergic to penicillin", pinned=True)
        plain = Note.objects.create(person=person, text="flight from Bari")
        html = logged_in.get(reverse("people:detail", args=[person.pk]), {"tab": "details"}).content.decode()
        assert "allergic to penicillin" in html and "flight from Bari" not in html and 'name="pinned"' not in html
        html = logged_in.get(reverse("people:detail", args=[person.pk])).content.decode()
        timeline = html.split('id="timeline"')[1]
        assert "flight from Bari" in timeline and reverse("people:note_pin", args=[plain.pk]) in timeline
        assert reverse("people:note_edit", args=[pinned.pk]) in timeline

    def test_notes_typed_when_creating_become_first_note(self, logged_in):
        logged_in.post(reverse("people:lead_create"), {"name": "x.y", "received_at": "2026-10-25T10:00", "notes": "saw the ad twice"})
        logged_in.post(reverse("people:patient_create"), {"first_name": "P", "last_name": "Q", "preferred_language": "it", "first_note": "prefers mornings"})
        assert set(Note.objects.values_list("text", flat=True)) == {"saw the ad twice", "prefers mornings"}

    def test_activity_shows_changes_to_person_but_not_notes(self, logged_in):
        person = Person.objects.create(first_name="A")
        Note.objects.create(person=person, text="hello")
        html = logged_in.get(reverse("people:detail", args=[person.pk]), {"tab": "history"}).content.decode()
        assert "Created" in html and "note: hello" not in html


def test_patient_list_columns_and_sorting(logged_in):
    from datetime import date
    from decimal import Decimal

    from apps.finance.models import Payment
    from apps.people import services
    from apps.visits.models import Visit, VisitItem

    def patient(first, journey):
        person = Person.objects.create(first_name=first, last_name="Test")
        services.make_patient(person)
        person.patient.journey_stage = journey
        person.patient.save()
        return person

    owes = patient("Owes", "arrived")
    owes.international = True  # the journey shows only for patients who come through a preventiv or Meta (2026-12-17)
    owes.save()
    done = Visit.objects.create(person=owes, number=1, status="done", date=date(2026, 10, 1))
    VisitItem.objects.create(visit=done, name="Implant", unit_price=Decimal("900"))
    Payment.objects.create(person=owes, visit=done, amount=Decimal("100"), date=date(2026, 10, 1))
    Visit.objects.create(person=owes, number=2, status="booked", date=date(2030, 1, 15))
    patient("Clear", "completed")
    html = logged_in.get(reverse("people:patient_list"), {"sort": "-balance"}).content.decode()
    assert html.index("Owes Test") < html.index("Clear Test")
    assert "800.00" in html, "still to pay"
    assert "15.01" in html, "next visit"
    assert html.count('class="pill j-') == 1  # the journey only by the international patient's name
    html = logged_in.get(reverse("people:patient_list"), {"show": "owes"}).content.decode()
    assert "Owes Test" in html and "Clear Test" not in html  # owner, 2026-12-17: the "Not paid" filter


def test_return_address_after_logging_a_contact_stays_inside_the_crm(logged_in):
    from django.utils import timezone

    person = Person.objects.create(first_name="Safe", last_name="Next")
    url = reverse("people:log_contact", args=[person.pk])
    r = logged_in.post(url, {"channel": "whatsapp", "outcome": "reached", "follow_up": "", "next": "https://evil.example/x",
                           "at": timezone.localtime().strftime("%Y-%m-%dT%H:%M")})
    assert r.status_code == 302 and not r.url.startswith("http")
