"""The clinic's whole daily flow through the real pages, start to finish (rundown of 2026-10-25):

lead arrives → contacted → becomes patient → preventiv with extra cost → PDF preview → sent (PDF stored, follow-up)
→ accepted → visits planned from it → video call booked → payment with receipt → visit done with its PDF → photo uploaded
and before/after → costs → Money tab, Finances, Campaigns, Today, history, CSV export.
"""

import io
import re
from datetime import timedelta
from decimal import Decimal

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from apps.audit.models import AuditLog
from apps.catalogue.models import Service
from apps.documents.models import Document
from apps.finance.models import Expense, Payment
from apps.people.models import ContactEvent, FollowUp, Lead, Person
from apps.quotations.models import QuotationVersion
from apps.visits.models import Visit

pytestmark = pytest.mark.django_db
D = Decimal


def form_data(html, form_id=None):
    """Every field of a form as the browser would send it."""
    if form_id:
        html = html.split(f'id="{form_id}"')[1].split("</form>")[0]
    data = {}
    for m in re.finditer(r"<input[^>]*>", html):
        tag = m.group(0)
        name = re.search(r'name="([^"]+)"', tag)
        if not name or "__prefix__" in name.group(1) or name.group(1) == "csrfmiddlewaretoken":
            continue
        if ('type="checkbox"' in tag or 'type="radio"' in tag) and "checked" not in tag:
            continue
        value = re.search(r'value="([^"]*)"', tag)
        data[name.group(1)] = value.group(1) if value else ""
    for m in re.finditer(r'<select[^>]*name="([^"]+)"[^>]*>(.*?)</select>', html, re.S):
        if "__prefix__" not in m.group(1):
            chosen = re.search(r'<option value="([^"]*)"[^>]*selected', m.group(2))
            data[m.group(1)] = chosen.group(1) if chosen else ""
    for m in re.finditer(r'<textarea[^>]*name="([^"]+)"[^>]*>(.*?)</textarea>', html, re.S):
        if "__prefix__" not in m.group(1):
            data[m.group(1)] = m.group(2).strip()
    return data


def photo():
    buf = io.BytesIO()
    Image.new("RGB", (800, 600), "white").save(buf, "JPEG")
    return SimpleUploadedFile("smile.jpg", buf.getvalue(), content_type="image/jpeg")


def test_the_whole_flow(client, django_user_model):
    client.force_login(django_user_model.objects.create_user("clinic", password="x" * 12, is_staff=True, is_superuser=True))
    ok = lambda r: r.status_code in (200, 302)  # noqa: E731

    # 1. A lead arrives (typed by hand here; Meta leads arrive the same way) and shows on Today.
    r = client.post(reverse("people:lead_create"), {"name": "giulia.bianchi", "international": "on", "phone": "+39 345 765 4321",
                                                    "received_at": timezone.now().strftime("%Y-%m-%dT%H:%M"),
                                                    "campaign_name": "Implants Italia", "notes": "wants 4 implants"})
    assert r.status_code == 302
    lead = Lead.objects.get()
    person = lead.person
    assert "giulia.bianchi" in client.get(reverse("core:home")).content.decode()

    # 2. Contacted on WhatsApp, with a follow-up in 2 days.
    r = client.post(reverse("people:log_contact", args=[person.pk]), {
        "channel": "whatsapp", "outcome": "interested", "summary": "sent prices", "follow_up": "2",
        "at": timezone.now().strftime("%Y-%m-%dT%H:%M"), "stage": "contacted"})
    assert r.status_code == 302 and ContactEvent.objects.count() == 1 and FollowUp.objects.filter(status="open").count() == 1

    # 3. A video call is booked for tomorrow 16:30 and shows under Tomorrow on Today.
    tomorrow = timezone.localdate() + timedelta(days=1)
    client.post(reverse("people:follow_up_add", args=[person.pk]), {"kind": "video", "due_on": tomorrow.isoformat(),
                                                                    "time": "16:30", "reason": "consultation"})
    assert "consultation" in client.get(reverse("core:home")).content.decode().split("Tomorrow")[1]

    # 4. The lead becomes a patient with the real name.
    r = client.post(reverse("people:lead_convert", args=[lead.pk]), {"first_name": "Giulia", "last_name": "Bianchi"})
    person.refresh_from_db()
    assert r.status_code == 302 and person.is_patient and person.display_name == "Giulia Bianchi"

    # 5. A preventiv: two treatments from the price list over two visits, and an extra travel cost.
    r = client.post(reverse("quotations:create", args=[person.pk]))
    version = QuotationVersion.objects.get()
    url = reverse("quotations:version", args=[version.pk])
    data = form_data(client.get(url).content.decode(), "builder")
    implant, crown = Service.objects.get(name_en="Premium titanium dental implant + abutment"), Service.objects.get(name_en="Zirconia crown")
    data.update({"action": "save", "lines-TOTAL_FORMS": "2", "lines-INITIAL_FORMS": "0",
                 "lines-0-service": implant.pk, "lines-0-quantity": "4", "lines-0-visit_no": "1",
                 "lines-1-service": crown.pk, "lines-1-teeth": "14-24", "lines-1-visit_no": "2",
                 "extras-TOTAL_FORMS": "1", "extras-INITIAL_FORMS": "0", "extras-0-name": "Travel costs", "extras-0-amount": "200"})
    assert client.post(url, data).status_code == 302
    assert version.lines.count() == 2 and version.extras.count() == 1

    # 6. PDF preview (draft, marked DRAFT, not stored), then save and send: the PDF is stored once, follow-up planned.
    data = form_data(client.get(url).content.decode(), "builder")
    preview = client.post(url, {**data, "action": "save_preview"}, follow=True)
    assert preview["Content-Type"] == "application/pdf"
    data = form_data(client.get(url).content.decode(), "builder")
    assert client.post(url, {**data, "action": "save_send"}).status_code == 302
    version.refresh_from_db()
    assert version.status == "sent" and version.pdf and client.get(reverse("quotations:pdf", args=[version.pk])).status_code == 200
    assert "Preventivi waiting for an answer" in client.get(reverse("core:home")).content.decode()

    # 7. Accepted, then the visits are planned from it.
    assert ok(client.post(url, {"action": "accept", "accepted_on": timezone.localdate().isoformat(), "note": "by WhatsApp"}))
    version.refresh_from_db()
    assert version.status == "accepted"
    client.post(reverse("visits:plan", args=[version.pk]))
    v1, v2 = Visit.objects.order_by("number")
    from apps.quotations.totals import compute

    price = compute(version)["options"][0]["total"]
    assert v1.share + v2.share == price and v1.share == price / 2  # half at visit 1, half at visit 2 (as on the PDF)

    # 8. Visit 1 is booked and done; a payment for it with a receipt; the visit PDF is ready.
    from apps.finance.tests.payment_page import check_and_save

    check_and_save(client, person, {"amount": "500", "currency": "EUR", "method": "card", "visit": v1.pk, "note": ""})
    client.post(reverse("visits:done", args=[v1.pk]))
    payment = Payment.objects.get()
    assert client.get(reverse("finance:payment_receipt", args=[payment.pk]))["Content-Type"] == "application/pdf"
    assert client.get(reverse("visits:pdf", args=[v1.pk]))["Content-Type"] == "application/pdf"

    # 8b. Visit 2 gets an appointment (booking it), the flight to the clinic and a payment due at that visit.
    day = timezone.localdate() + timedelta(days=30)
    client.post(reverse("visits:appointment_new", args=[v2.pk]), {"starts_at": f"{day}T10:00", "duration_minutes": 60,
                                                                 "what": "Crowns", "status": "planned"})
    v2.refresh_from_db()
    assert v2.status == "booked" and v2.date == day
    client.post(reverse("finance:expense_create", args=[person.pk]), {
        "category": "flight", "amount": "95", "currency": "EUR", "date": timezone.localdate().isoformat(), "status": "paid",
        "paid_by": "clinic", "visit": v2.pk, "direction": "arrival", "ends_at": f"{day}T08:40", "route": "BGY → TIA"})
    client.post(reverse("finance:payment_create", args=[person.pk]), {
        "later": "on", "amount": "1200", "currency": "EUR", "method": "cash", "visit": v2.pk})
    week = client.get(reverse("visits:calendar"), {"week": day.isoformat()}).content.decode()
    assert "Crowns" in week and "BGY → TIA" in week

    # 9. Money tab: the preventiv's price (treatments + travel, €2,600) in two halves. K1a recheck: only the finished
    # visit 1 (€1,300) is owed, €500 paid, €800 still to pay; booked visit 2 (€1,300) is shown apart as planned.
    money = client.get(reverse("people:detail", args=[person.pk]), {"tab": "money"}).content.decode()
    assert "€1,300.00" in money and "€500.00" in money and "€800.00" in money and "To be paid at the next visit" in money
    assert "Planned, not done yet €1,300.00" in money and "€2,100.00" not in money

    # 10. A flight cost, a photo in Before photos, and the before/after page.
    client.post(reverse("finance:expense_create", args=[person.pk]), {
        "category": "flight", "amount": "130", "currency": "EUR", "date": timezone.localdate().isoformat(),
        "status": "paid", "paid_by": "clinic"})
    client.post(reverse("documents:upload", args=[person.pk]), {"folder": "before", "files": [photo()]})
    assert Expense.objects.count() == 2 and Document.objects.count() == 1
    assert client.get(reverse("documents:compare", args=[person.pk])).status_code == 200

    # 11. Every page of the patient file and the clinic pages open.
    for tab in ("overview", "preventivs", "visits", "money", "documents", "details", "history"):
        assert client.get(reverse("people:detail", args=[person.pk]), {"tab": tab}).status_code == 200, tab
    for name in ("core:home", "people:lead_list", "people:lead_board", "people:patient_list", "quotations:list",
                 "finance:overview", "marketing:campaigns", "core:settings", "marketing:meta", "backups:page",
                 "visits:calendar", "gcal:page", "core:data"):
        assert client.get(reverse(name)).status_code == 200, name

    # 12. Finances: received €500, costs €130; Received lists the patient's payment; the export includes both.
    received = client.get(reverse("finance:received")).content.decode()
    assert "Giulia Bianchi" in received and "€500.00" in received
    export = client.get(reverse("finance:overview"), {"export": "csv"}).content.decode("utf-8-sig")
    assert "500.00" in export and "-130.00" in export and "1200.00" not in export  # not paid yet: not in the export
    assert client.get(reverse("core:patient_export", args=[person.pk]))["Content-Type"] == "application/zip"

    # 13. Every change was recorded in the history.
    assert AuditLog.objects.filter(object_id=str(person.pk)).exists() and AuditLog.objects.count() > 20
    assert Person.objects.count() == 1
