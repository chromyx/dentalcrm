from decimal import Decimal, InvalidOperation

from django import forms
from django.core.exceptions import ValidationError
from django.utils import timezone
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from apps.catalogue.models import Service
from apps.core.money import AmountField, Currency, plain_amount
from apps.finance.models import Payment
from apps.people.forms import no_link
from apps.people.services import normalize_phone
from apps.quotations.services import parse_teeth
from apps.visits.models import OrthoNote

from apps.core import secrets as crypto

from .models import Chair, Doctor, LabMailbox, MessagingSettings, Receipt, WhatsAppSettings

PHOTO_FOLDERS = [("xray", gettext_lazy("X-ray")), ("before", gettext_lazy("Photo before")),
                 ("after", gettext_lazy("Photo after"))]
METHODS = [m for m in Payment.Method.choices if m[0] != Payment.Method.FINANCING]
REMINDERS = [("", gettext_lazy("No reminder")), (3, gettext_lazy("in 3 months")), (6, gettext_lazy("in 6 months")),
             (12, gettext_lazy("in 12 months"))]


class WhatsAppForm(forms.ModelForm):
    """Settings → WhatsApp. The key is never shown again: an empty box keeps the saved one."""

    token = forms.CharField(label=gettext_lazy("access token"), required=False, widget=forms.PasswordInput,
                            help_text=gettext_lazy("A permanent token of a system user (Business settings → System users). "
                                                   "Leave empty to keep the saved one."))

    class Meta:
        model = WhatsAppSettings
        fields = ["phone_number_id", "wait_template", "confirm_template", "reminder_template", "cancel_template", "aftercare_template",
                  "checkup_template", "payment_template"]

    def save(self, commit=True):
        if self.cleaned_data.get("token"):
            self.instance.token_encrypted = crypto.encrypt(self.cleaned_data["token"].strip())
        return super().save(commit)


class MessagingForm(forms.ModelForm):
    """Settings → Messages (N1)."""

    class Meta:
        model = MessagingSettings
        exclude = ["clinic_key"]
        widgets = {"send_from": forms.TimeInput(attrs={"type": "time"}, format="%H:%M"),
                   "send_until": forms.TimeInput(attrs={"type": "time"}, format="%H:%M")}

    def __init__(self, *args, **kwargs):
        from .quote_queue import pro
        super().__init__(*args, **kwargs)
        if not pro():
            self.fields.pop("quote_tasks", None)

    def clean_time_zone(self):
        from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

        try:
            ZoneInfo(self.cleaned_data["time_zone"])
        except (ZoneInfoNotFoundError, ValueError):
            raise forms.ValidationError(_("Unknown time zone, e.g. Europe/Tirane or Europe/Rome.")) from None
        return self.cleaned_data["time_zone"]

    def clean(self):
        data = super().clean()
        if data.get("send_from") and data.get("send_until") and data["send_from"] >= data["send_until"]:
            raise forms.ValidationError(_("“Send until” must be later than “send from”."))
        if data.get("active") and not any(data.get(c) for c in ("whatsapp", "sms", "email")):
            raise forms.ValidationError(_("Switch on at least one channel."))
        return data


class LabMailboxForm(forms.ModelForm):
    """Settings → Lab mailbox (1.5). Like WhatsApp: the password is never shown again, an empty box keeps it."""

    password = forms.CharField(label=gettext_lazy("app password"), required=False, widget=forms.PasswordInput,
                               help_text=gettext_lazy("Gmail: Google account → Security → App passwords. "
                                                      "Leave empty to keep the saved one."))

    class Meta:
        model = LabMailbox
        fields = ["active", "host", "username", "senders", "scan_prefix", "bill_senders", "bill_supplier", "trusted_receiver"]

    def clean_scan_prefix(self):
        prefix = self.cleaned_data.get("scan_prefix", "").strip().upper()
        if prefix and not (2 <= len(prefix) <= 5 and prefix.isascii() and prefix.isalpha()):
            raise forms.ValidationError(_("2 to 5 letters (A–Z)."))
        return prefix

    def clean(self):
        data = super().clean()
        if data.get("active") and not (data.get("username") and (data.get("senders") or data.get("bill_senders"))
                                       and (data.get("password") or self.instance.password_encrypted)):
            raise forms.ValidationError(_("Fill in the address, the app password and the lab's addresses first."))
        split = lambda text: {a.strip().lower() for a in (text or "").split(",") if a.strip()}  # noqa: E731
        if split(data.get("senders")) & split(data.get("bill_senders")):  # L1: one address, one route
            raise forms.ValidationError(_("An address cannot send both scans and bills: use a separate address for bills."))
        return data

    def save(self, commit=True):
        if self.cleaned_data.get("password"):
            self.instance.password_encrypted = crypto.encrypt(self.cleaned_data["password"].strip())
        return super().save(commit)


class PatientForm(forms.Form):
    """Klinika v2 → new patient: only the name is needed; everything else can be added later."""

    first_name = forms.CharField(label=gettext_lazy("first name"), max_length=80,
                                 error_messages={"required": gettext_lazy("Write the patient's name.")},
                                 widget=forms.TextInput(attrs={"autofocus": True, "autocomplete": "off"}))
    last_name = forms.CharField(label=gettext_lazy("last name"), max_length=80, required=False)
    phone = forms.CharField(label=gettext_lazy("phone"), max_length=30, required=False,
                            widget=forms.TextInput(attrs={"inputmode": "tel"}))
    allergies = forms.CharField(label=gettext_lazy("allergies"), max_length=500, required=False)
    consent_whatsapp = forms.BooleanField(label=gettext_lazy("agrees to messages by WhatsApp"), required=False)  # N1

    def clean_phone(self):
        return normalize_phone(self.cleaned_data["phone"], region="AL")  # local patients: 069… is Albanian; +39… still works

    def clean_first_name(self):
        return no_link(self.cleaned_data["first_name"])

    def clean_last_name(self):
        return no_link(self.cleaned_data["last_name"])


class RegisterForm(forms.Form):
    """Klinika v2 → the visit: what was done, by whom, photos, next appointment, check-up. Prices are on the rows and
    optional; the payment is on "Calculate the total"."""

    doctor = forms.ModelChoiceField(label=gettext_lazy("doctor"), queryset=Doctor.objects.filter(active=True),
                                    empty_label=None, widget=forms.RadioSelect,  # tap buttons
                                    error_messages={"required": gettext_lazy("Choose the doctor.")})
    date = forms.DateField(label=gettext_lazy("date"), initial=timezone.localdate,
                           widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"))
    currency = forms.ChoiceField(label=gettext_lazy("currency"), choices=Currency.choices, initial=Currency.ALL,
                                 widget=forms.RadioSelect)
    photo_folder = forms.ChoiceField(label=gettext_lazy("photos are"), choices=PHOTO_FOLDERS, initial="xray",
                                     widget=forms.RadioSelect)
    note = forms.CharField(label=gettext_lazy("clinical note (never printed)"), required=False,
                           widget=forms.Textarea(attrs={"rows": 2}))
    next_at = forms.DateTimeField(label=gettext_lazy("date and time"), required=False,
                                  widget=forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"))
    next_what = forms.CharField(label=gettext_lazy("what"), max_length=200, required=False)
    next_chair = forms.ModelChoiceField(label=gettext_lazy("chair"), queryset=Chair.objects.filter(active=True), required=False)
    remind_months = forms.TypedChoiceField(label=gettext_lazy("check-up"), required=False, coerce=int, empty_value=None,
                                           choices=REMINDERS, widget=forms.RadioSelect)
    # the orthodontic chart (owner, 2026-12-17): saved only when "Orthodontic visit" is ticked
    ortho = forms.BooleanField(label=gettext_lazy("Orthodontic visit"), required=False)
    appliance = forms.ChoiceField(label=gettext_lazy("appliance"), required=False,
                                  choices=[("", "—")] + OrthoNote.Appliance.choices)
    upper_wire = forms.CharField(label=gettext_lazy("upper wire / aligner"), max_length=100, required=False,
                                 widget=forms.TextInput(attrs={"placeholder": "0.014 NiTi"}))
    lower_wire = forms.CharField(label=gettext_lazy("lower wire / aligner"), max_length=100, required=False,
                                 widget=forms.TextInput(attrs={"placeholder": "0.016 NiTi"}))
    elastics = forms.CharField(label=gettext_lazy("elastics"), max_length=100, required=False,
                               widget=forms.TextInput(attrs={"placeholder": gettext_lazy("e.g. Class II")}))
    next_step = forms.CharField(label=gettext_lazy("next step"), max_length=300, required=False)

    ORTHO = ("appliance", "upper_wire", "lower_wire", "elastics", "next_step")

    def ortho_note(self):
        """The orthodontic row to save, or None when the box is not ticked."""
        data = self.cleaned_data
        return {k: data[k].strip() for k in self.ORTHO} if data.get("ortho") else None

    def __init__(self, *args, person=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.person = person
        # every visit belongs to a doctor (their schedule and earnings); a clinic with no doctors in Settings yet can still save
        self.fields["doctor"].required = self.fields["doctor"].queryset.exists()
        if not self.fields["next_chair"].queryset.exists():  # no chairs in Settings: no box
            del self.fields["next_chair"]

    def clean_next_at(self):
        value = self.cleaned_data["next_at"]
        if value and value <= timezone.now():
            raise ValidationError(_("The next appointment must be in the future."))
        return value


class PriceForm(forms.Form):
    """Klinika v2 → Calculate the total: one price per treatment or one agreed total, free, and the payment (now, part,
    or later with a date). No "final total" box (owner, 2026-12-17): the total is the prices; the doctor edits the visit."""

    way = forms.ChoiceField(label=gettext_lazy("price"), widget=forms.RadioSelect, initial="items",
                            choices=[("items", gettext_lazy("A price for each treatment")),
                                     ("agreed", gettext_lazy("One total for the visit"))])
    agreed_total = AmountField(label=gettext_lazy("agreed total"), min_value=0, max_digits=10, decimal_places=2,
                                      required=False, widget=forms.TextInput(attrs={"inputmode": "decimal", "autocomplete": "off"}))
    free = forms.BooleanField(label=gettext_lazy("Free: the patient pays nothing for this visit"), required=False)
    paid = AmountField(label=gettext_lazy("paid now"), min_value=0, max_digits=10, decimal_places=2, required=False,
                              widget=forms.TextInput(attrs={"inputmode": "decimal", "autocomplete": "off"}))
    method = forms.ChoiceField(label=gettext_lazy("how they paid"), choices=METHODS, initial=Payment.Method.CASH,
                               widget=forms.RadioSelect)
    pay_by = forms.DateField(label=gettext_lazy("pays the rest by"), required=False,
                             widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"))

    def clean(self):
        data = super().clean()
        if data.get("way") == "agreed" and not data.get("free") and data.get("agreed_total") is None:
            self.add_error("agreed_total", _("Write the agreed total."))
        return data


def money_ok(amount):
    """A price the database keeps exactly: a number from 0, below 100 million, at most 2 decimals."""
    return amount.is_finite() and 0 <= amount < 10 ** 8 and amount == amount.quantize(Decimal("0.01"))


class PayDebtsForm(forms.Form):
    method = forms.ChoiceField(label=gettext_lazy("how they paid"), choices=METHODS, initial=Payment.Method.CASH,
                               widget=forms.RadioSelect)
    # F1c review: no date box. A payment is dated the day it is taken (today); the visit keeps its own service date.


def _amount(text):
    text = plain_amount(text)
    if not text:
        return None
    try:
        amount = Decimal(text)
    except InvalidOperation:
        return False
    return amount if money_ok(amount) else False


def posted_amounts(post, prefix, keys):
    """{key: amount or None} from the boxes named <prefix><key> (a price per treatment, a doctor's share), and the keys
    whose box holds something that is not a price."""
    amounts, wrong = {}, []
    for key in keys:
        if f"{prefix}{key}" not in post:  # no box on the page: nothing to change
            continue
        value = _amount(post.get(f"{prefix}{key}"))
        if value is False:
            wrong.append(key)
        else:
            amounts[key] = value
    return amounts, wrong


def posted(post):
    """The rows as posted: (service, name, teeth, quantity, price, doctor, note) each; a missing quantity, doctor or
    note box counts as empty."""
    names = post.getlist("row_name")
    qtys = post.getlist("row_qty") + [""] * len(names)
    doctors = post.getlist("row_doctor") + [""] * len(names)
    notes = post.getlist("row_note") + [""] * len(names)
    return zip(post.getlist("row_service"), names, post.getlist("row_teeth"), qtys, post.getlist("row_price"), doctors,
               notes)


def treatment_rows(post):
    """The treatment rows typed on the page: [{"service", "name", "teeth", "quantity", "unit_price"}], and the errors
    found. An empty quantity means the number of teeth (or 1); an empty price stays None (priced later)."""
    services = {str(s.pk): s for s in Service.objects.filter(active=True)}
    doctors = {str(d.pk): d for d in Doctor.objects.filter(active=True)}
    rows, errors = [], []
    for n, (service_id, name, teeth, qty, price, doctor, note) in enumerate(posted(post), 1):
        name, price, qty = name.strip(), price.strip().replace(" ", ""), qty.strip()
        service = services.get(service_id)
        if not (name or service or price):
            continue  # an empty row is simply left out
        if not name and not service:
            errors.append(_("Row %(n)s: write the treatment.") % {"n": n})
            continue
        try:
            row_teeth = parse_teeth(teeth)
        except ValidationError as exc:
            errors.append(_("Row %(n)s: %(error)s") % {"n": n, "error": " ".join(exc.messages)})
            continue
        if qty and not (qty.isdigit() and 1 <= int(qty) <= 999):
            errors.append(_("Row %(n)s: the quantity must be a whole number from 1 to 999.") % {"n": n})
            continue
        if price:
            try:
                price = Decimal(plain_amount(price))
            except InvalidOperation:
                price = Decimal("-1")
            if not money_ok(price):
                errors.append(_("Row %(n)s: the price must be a number.") % {"n": n})
                continue
        # no price is fine (Klinika v2): the visit waits for "Calculate the total"
        rows.append({"service": service, "name": name, "teeth": row_teeth, "quantity": int(qty) if qty else None,
                     "unit_price": price if price != "" else None, "doctor": doctors.get(doctor),
                     "note": note.strip()})
    return rows, errors


EXTRAS = [gettext_lazy("Taxi"), gettext_lazy("Food"), gettext_lazy("Hotel"), gettext_lazy("Other")]


def posted_extras(post):
    return list(zip(post.getlist("extra_name"), post.getlist("extra_price")))


def extra_rows(post):
    """The other costs (taxi, food, hotel…) typed before the payment: rows counted in the total, never a doctor's work."""
    rows, errors = [], []
    for n, (name, price) in enumerate(posted_extras(post), 1):
        name, price = name.strip(), plain_amount(price)
        if not (name or price):
            continue
        try:
            amount = Decimal(price)
        except InvalidOperation:
            amount = Decimal("-1")
        if not name or not money_ok(amount):
            errors.append(_("Other cost %(n)s: write what it is and its price.") % {"n": n})
            continue
        rows.append({"service": None, "name": name, "teeth": [], "quantity": 1, "unit_price": amount,
                     "is_extra": True, "doctor": None})
    return rows, errors


class DoctorForm(forms.ModelForm):
    """Settings → Doctors row. The code is typed once and kept hashed: empty keeps the code there is."""

    new_code = forms.RegexField(regex=r"^\d{4,8}$", required=False, label=gettext_lazy("code"),
                                widget=forms.PasswordInput(attrs={"inputmode": "numeric", "autocomplete": "new-password"}),
                                error_messages={"invalid": gettext_lazy("4 to 8 digits.")})

    class Meta:
        model = Doctor
        fields = ["name", "email", "active", "order"]

    def save(self, commit=True):
        if self.cleaned_data.get("new_code"):
            self.instance.set_code(self.cleaned_data["new_code"])
        return super().save(commit)


class BaseDoctorFormSet(forms.BaseModelFormSet):
    def clean(self):
        """A code opens one doctor's money, so two doctors never share one."""
        super().clean()
        seen = set()
        for form in self.forms:
            code = form.cleaned_data.get("new_code") if hasattr(form, "cleaned_data") else ""
            if not code:
                continue
            other = Doctor.by_code(code)
            if code in seen or (other and other.pk != form.instance.pk):
                form.add_error("new_code", _("Another doctor has this code. Choose a different one."))
            seen.add(code)


class ReceiptForm(forms.ModelForm):
    class Meta:
        model = Receipt
        fields = ["nivf", "public"]
