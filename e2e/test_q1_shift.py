"""Q1: one continuous shift in Chromium at phone (390 px) and computer (1280 px) size, logged in as the clinic's
administrator with month-end permission. After the login only visible controls are used: no goto.
Today → find the patient → book from the chart → Today shows it → Klinika → register the visit → take payment →
receipt → back to the file → upload an x-ray → preventiv (switched on in the package, never skipped) → follow-up → Close month.
Counts clicks, typed fields, how often the patient's name is typed, and machine time (not a human timing:
docs/kartela/Q1.md). A second test goes Back after a saved payment, Reloads, goes Back again and types another amount
through the same screens. Synthetic data only. Prints one line per size: Q1SHIFT {...}."""

import hashlib
import json
import re
import time
from decimal import Decimal

import pytest
from django.urls import reverse
from django.utils import timezone

pytestmark = pytest.mark.django_db(transaction=True)


class Walk:
    def __init__(self, page, phone):
        self.page, self.phone, self.tasks, self.current = page, phone, {}, None

    def task(self, name):
        self.current = name
        self.tasks[name] = {"clicks": 0, "typed": 0, "name_typed": 0, "pages": 0, "seconds": time.perf_counter()}

    def done(self):
        row = self.tasks[self.current]
        row["seconds"] = round(time.perf_counter() - row["seconds"], 2)

    def click(self, locator):
        self.tasks[self.current]["clicks"] += 1
        locator.click()
        self.page.wait_for_load_state()

    def type(self, locator, value, name=False):
        row = self.tasks[self.current]
        row["typed"] += 1
        row["name_typed"] += int(name)
        locator.fill(value)

    def opened(self, url_part):
        self.page.wait_for_url(re.compile(url_part))
        self.tasks[self.current]["pages"] += 1

    def menu(self, label):
        """A menu item as a person reaches it: the bottom bar on a phone, else "More" first; the side menu on a computer."""
        bar = self.page.locator(f".bottom-bar a:visible:has-text('{label}')")
        if self.phone and not bar.count():
            self.click(self.page.locator("#menu-btn"))
        target = bar if bar.count() else self.page.locator(f"#sidebar a:visible:has-text('{label}')")
        self.click(target.first)

    def no_sideways(self):
        assert self.page.evaluate("document.documentElement.scrollWidth - window.innerWidth") <= 1


@pytest.fixture
def desk(django_user_model, live_server, page, errors, settings):
    from apps.clinic.models import Doctor
    from apps.core.models import ClinicPackage, ExchangeRate
    from apps.people.models import Person
    from apps.people.services import make_patient

    settings.KARTELA_PLAN, settings.KARTELA_CONFIG_VERSION = "", 0
    ClinicPackage.objects.update_or_create(pk=1, defaults={"plan": "klinika", "module_overrides": {"preventiva": True},
                                                           "config_version": 1})  # the estimate is switched on
    ExchangeRate.objects.create(all_per_eur=Decimal("100"))
    Doctor.objects.create(name="Dr. Prova")
    arta = Person.objects.create(first_name="Arta", last_name="Provë", phone="+355691110000")
    make_patient(arta)
    from django.contrib.auth.models import Permission
    admin = django_user_model.objects.create_user("desk", password="e2e-only-pass-1", is_staff=True)  # Admin
    admin.user_permissions.add(Permission.objects.get(content_type__app_label="finance", codename="add_dayclose"))
    page.set_default_timeout(10000)
    page.goto(live_server.url + reverse("accounts:login"))  # the only address typed: the login page
    page.fill("[name=username]", "desk")
    page.fill("[name=password]", "e2e-only-pass-1")
    page.press("[name=password]", "Enter")
    page.wait_for_url(lambda url: "/login" not in url)
    return page, arta


def _find_and_open(w, arta):
    w.menu("Patients")
    w.opened(r"/patients/")
    box = w.page.locator("[name=q]:visible").first
    w.type(box, "Arta", name=True)
    box.press("Enter")
    w.page.wait_for_load_state()
    w.click(w.page.locator(f"a[href$='/people/{arta.pk}/']:visible").first)
    w.opened(rf"/people/{arta.pk}/")


def _register_and_pay(w, arta, paid=None):
    page = w.page
    w.menu("Klinika")
    w.opened(r"/klinika/$")
    w.click(page.locator(f"a[href*='/klinika/new/{arta.pk}/?appointment=']:visible").first)  # "Register the visit"
    w.opened(rf"/klinika/new/{arta.pk}/")
    if not page.locator("input[name=doctor]:checked").count():
        w.click(page.locator("label.k-seg-opt:has(input[name=doctor]):visible").first)
    w.type(page.locator("[name=row_name]:visible").first, "Mbushje")
    w.type(page.locator("[name=row_price]:visible").first, "3000")
    w.no_sideways()
    w.click(page.locator("#k-form button.k-save-btn[value=pay]:visible").first)
    w.opened(r"/klinika/visit/\d+/price/")
    if paid is not None:
        w.type(page.locator("[name=paid]:visible").first, paid)
    w.click(page.locator("#p-form button.k-save-btn[value=pay]:visible").first)
    w.click(page.locator("button[value=save_payment]:visible"))
    w.opened(r"/klinika/receipt/\d+/")


def test_one_shift_from_today_to_close_the_month_with_visible_controls_only(desk, size, monkeypatch):
    from apps.documents.models import Document
    from apps.finance.models import DayClose, Payment
    from apps.people.models import FollowUp, Person
    from apps.people.services import make_patient
    from apps.quotations.models import Quotation
    from apps.visits.models import Appointment, Visit

    page, arta = desk
    twin = Person.objects.create(first_name="Arta", last_name="Provë", phone="+355691119999")  # same name, other person
    make_patient(twin)
    w = Walk(page, size == "phone")
    assert page.locator("#schedule:visible, a[href='#schedule']:visible").count()  # landed on Today

    w.task("find")  # target 3 s (ROADMAP Q1–R1)
    _find_and_open(w, arta)
    w.done()

    w.task("appointment")  # target 15 s
    w.click(page.locator("a[href*='tab=visits']:visible").first)
    w.click(page.locator(f"a[href*='person={arta.pk}']:visible:has-text('New appointment')").first)
    w.opened(r"/book/")
    page.select_option("[name=doctor]", label="Dr. Prova")  # today 09:00 is already filled in
    w.tasks["appointment"]["typed"] += 1
    w.no_sideways()
    w.click(page.get_by_role("button", name="Save the appointment"))
    assert Appointment.objects.filter(visit__person=arta, starts_at__date=timezone.localdate()).count() == 1
    w.menu("Today")
    assert "Arta Provë" in page.locator("#schedule").inner_text()  # the booking is on today's schedule
    w.done()

    w.task("visit_payment_receipt")  # targets 20 s for the visit and 5 s for the payment
    _register_and_pay(w, arta)
    visit = Visit.objects.get(person=arta, items__name="Mbushje")
    assert visit.status == Visit.Status.DONE and visit.appointments.get().status == Appointment.Status.DONE
    assert Payment.objects.get(person=arta).amount == Decimal("3000")
    w.no_sideways()
    w.done()

    w.task("file_and_document")
    w.click(page.locator("a:visible:has-text('Patient file')").first)
    w.opened(rf"/people/{arta.pk}/")
    w.click(page.locator("a[href*='tab=documents']:visible").first)
    xray = _png()
    page.locator("#upload-form input[name=files][multiple]").set_input_files(
        files=[{"name": "xray.png", "mimeType": "image/png", "buffer": xray}])  # the file chooser's result
    w.tasks["file_and_document"]["clicks"] += 1  # choosing the file
    page.wait_for_url(re.compile(r"uploaded="), timeout=20000)
    doc = Document.objects.get()
    assert doc.person_id == arta.pk and not twin.documents.exists()  # on Arta, never on the other Arta
    assert doc.sha256 == hashlib.sha256(xray).hexdigest()  # the upload's own fingerprint (photos are stored lighter)
    with doc.file.open("rb") as stored:
        assert stored.read(4)  # the stored file is there and readable
    w.done()

    w.task("preventiv")
    estimate = page.locator("form[action*='/preventivs/'] button.qa:visible")
    assert estimate.count() == 1  # switched on: the step is never skipped
    w.click(estimate.first)
    w.opened(r"/preventivs/")
    assert Quotation.objects.filter(person=arta).count() == 1
    w.click(page.locator(f"a[href*='/people/{arta.pk}/']:visible:has-text('Arta')").first)
    w.opened(rf"/people/{arta.pk}/")
    w.done()

    w.task("follow_up")
    w.click(page.locator("a:visible:has-text('+ Follow-up')").first)
    w.opened(r"/follow-up/")
    w.type(page.locator("[name=due_on]"), f"{timezone.localdate():%Y-%m-%d}")
    w.type(page.locator("[name=reason]"), "Kontroll pas mbushjes")
    w.click(page.get_by_role("button", name="Save", exact=True))
    w.opened(rf"/people/{arta.pk}/")
    assert FollowUp.objects.filter(person=arta, reason="Kontroll pas mbushjes").count() == 1
    w.done()

    # Advance the synthetic shift to the final day, keeping the payment in this month.
    from calendar import monthrange
    today = timezone.localdate()
    end = today.replace(day=monthrange(today.year, today.month)[1])
    original = timezone.localdate
    monkeypatch.setattr(timezone, "localdate", lambda *a, **kw: original(*a, **kw) if a or kw else end)
    w.task("close_the_month")
    w.menu("Finances")
    w.click(page.locator("a:visible:has-text('Close month')").first)
    w.opened(r"/money/month-close/")
    for box in page.locator("input[name^=counted_]:visible").all():
        w.type(box, "3000" if box.get_attribute("name") == "counted_ALL" else "0")
    w.no_sideways()
    w.click(page.get_by_role("button", name="Close month"))
    assert DayClose.objects.filter(day=timezone.localdate()).count() == 1
    assert Payment.objects.filter(person=arta).count() == 1
    w.done()

    retyped = sum(t["name_typed"] for t in w.tasks.values()) - 1  # typed once to find her; never again
    assert retyped == 0
    print("Q1SHIFT", json.dumps({"size": size, "tasks": w.tasks, "patient_name_retyped": retyped}))


def test_back_after_a_saved_payment_then_another_amount(desk, size):
    """Back after "Save the payment": Chromium shows its resubmission screen for the checked page (ERR_CACHE_MISS), so no
    stale form can be edited (Reload on that screen is not driven: Chromium detaches the page there). Back once
    more gives a fresh payment page (a new key, "Paid so far" shown): another amount typed there is a second, visible
    payment. The old page's key with another amount is refused (view level: test_q1_closure, Q1-6)."""
    from playwright.sync_api import Error

    from apps.clinic.models import Doctor
    from apps.finance.models import Payment
    from apps.visits import services
    from apps.visits.models import Appointment, Visit

    page, arta = desk
    when = timezone.localtime().replace(hour=9, minute=0, second=0, microsecond=0)
    services.book(arta, Appointment(starts_at=when, duration_minutes=30), Doctor.objects.get(name="Dr. Prova"))
    w = Walk(page, size == "phone")
    w.task("pay_then_back")
    _register_and_pay(w, arta, paid="1000")
    first = Payment.objects.get(person=arta)
    assert first.amount == Decimal("1000")
    try:
        page.go_back()  # the browser's Back button
        resubmit_screen = False
    except Error as exc:
        assert "ERR_CACHE_MISS" in str(exc)
        resubmit_screen = True
    if resubmit_screen:  # a person presses Back once more; the error screen swaps the page, so try until attached
        assert Payment.objects.filter(person=arta).count() == 1
        for _attempt in range(5):
            try:
                page.go_back()
                break
            except Error:
                page.wait_for_timeout(300)
    page.wait_for_load_state()
    box = page.locator("[name=paid]:visible")
    assert box.count(), page.url  # a payment page again
    old_key = page.locator("input[name=request_key]").first.get_attribute("value") == first.request_key
    w.type(box.first, "1500")
    w.click(page.locator("#p-form button.k-save-btn[value=pay]:visible").first)
    again = page.locator("button[value=save_payment]:visible")
    if again.count():
        w.click(again)
    payments = Payment.objects.filter(person=arta).order_by("pk")
    if old_key:  # the old page came back from history: refused, nothing new
        assert "already saved with another amount" in page.locator("body").inner_text()
        assert [p.amount for p in payments] == [Decimal("1000")]
    else:  # a fresh page: a second payment the desk saw and checked, on the same visit, nothing replaced
        page.wait_for_url(re.compile(r"/klinika/receipt/\d+/"))
        assert [p.amount for p in payments] == [Decimal("1000"), Decimal("1500")]
        assert {p.visit_id for p in payments} == {first.visit_id}
    assert Visit.objects.filter(person=arta).count() == 1
    print("Q1BACK", json.dumps({"size": size, "resubmit_screen": resubmit_screen, "old_key_page": old_key}))


def _png():
    from io import BytesIO

    from PIL import Image

    out = BytesIO()
    Image.new("L", (16, 16), 128).save(out, "PNG")
    return out.getvalue()
