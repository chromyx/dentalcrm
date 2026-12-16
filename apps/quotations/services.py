"""Preventiv rules. Views only call these functions."""

import re
import unicodedata
from datetime import timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _
from django.utils.translation import override

from apps.catalogue.models import Service, TextBlock
from django.db.models import Q

from apps.core.models import ClinicSettings, ExchangeRate

from . import totals as calc
from .models import Quotation, QuotationExtra, QuotationLine, QuotationOption, QuotationText, QuotationVersion

VALID_TEETH = {q * 10 + n for q in (1, 2, 3, 4) for n in range(1, 9)}
UPPER_ORDER = [18, 17, 16, 15, 14, 13, 12, 11, 21, 22, 23, 24, 25, 26, 27, 28]
LOWER_ORDER = [48, 47, 46, 45, 44, 43, 42, 41, 31, 32, 33, 34, 35, 36, 37, 38]


# ---------- References ----------

def _initials(person):
    def first_letter(text):
        text = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode()
        letters = re.sub(r"[^A-Za-z]", "", text)
        return letters[:1].upper()

    initials = first_letter(person.first_name) + first_letter(person.last_name)
    return initials or first_letter(person.display_name) or "X"


def next_reference(person, when=None):
    """DDC + month + 2-digit year + patient initials, e.g. DDC1026-MF; DDC1026-MF2 if taken."""
    when = when or timezone.localdate()
    prefix = ClinicSettings.get().quote_reference_prefix
    base = f"{prefix}{when:%m%y}-{_initials(person)}"
    reference, n = base, 1
    while Quotation.all_objects.filter(reference=reference).exists():
        n += 1
        reference = f"{base}{n}"
    return reference


# ---------- Teeth ----------

def parse_teeth(text):
    """'14-24, 36 46' -> [14, 13, 12, 11, 21, 22, 23, 24, 36, 46]. Ranges follow the arch across the midline."""
    teeth = []
    for token in re.split(r"[,\s;]+", (text or "").strip()):
        if not token:
            continue
        if "-" in token:
            start, _sep, end = token.partition("-")
            if not (start.isdigit() and end.isdigit()):
                raise ValidationError(_("“%(token)s” is not a tooth range.") % {"token": token})
            a, b = int(start), int(end)
            arch = UPPER_ORDER if a in UPPER_ORDER and b in UPPER_ORDER else LOWER_ORDER if a in LOWER_ORDER and b in LOWER_ORDER else None
            if arch is None:
                raise ValidationError(_("A range must stay on one arch (upper 11–28 or lower 31–48)."))
            i, j = arch.index(a), arch.index(b)
            teeth.extend(arch[min(i, j): max(i, j) + 1])
        elif token.isdigit() and int(token) in VALID_TEETH:
            teeth.append(int(token))
        else:
            raise ValidationError(_("“%(token)s” is not a tooth number (11–48).") % {"token": token})
    seen = set()
    return [t for t in teeth if not (t in seen or seen.add(t))]


def format_teeth(teeth):
    return ", ".join(str(t) for t in teeth or [])


# ---------- Money ----------

def _convert(amount, version):
    """List prices are in EUR; on a lek preventiv they are converted once with the frozen rate."""
    if amount is None or version.currency == "EUR":
        return amount
    if version.rate_used is None:
        rate = ExchangeRate.current()
        if rate is None:
            raise ValidationError(_("Add the EUR → ALL exchange rate in Settings before making a preventiv in lek."))
        version.rate_used = rate.all_per_eur
        version.save()
    return calc.rnd(amount * version.rate_used, "ALL")


def _local_lek(version):
    return version.currency == "ALL" and not version.quotation.person.international


def list_price(service, version):
    """The price-list price in this preventiv's currency. A local patient's lek preventiv uses the lek price list, like
    Klinika (owner, 2026-12-11); otherwise the euro price, converted once with the frozen rate."""
    if _local_lek(version):
        if service.price_lek is None:
            _convert(service.price, version)  # freezes the rate on the version (or says it is missing)
        return service.lek_price(version.rate_used)
    return _convert(service.price, version)


def list_standard(service, version):
    """The crossed-out standard price; a local lek preventiv shows one price only."""
    return None if _local_lek(version) else _convert(service.standard_price, version)


def ensure_draft(version):
    if version.is_locked:
        raise ValidationError(_("This version was already sent and can't change. Use “Revise” to make a new version."))


# ---------- Creating and editing ----------

@transaction.atomic
def create_quotation(person):
    clinic = ClinicSettings.get()
    quotation = Quotation.objects.create(person=person, reference=next_reference(person), is_sample=person.is_sample)
    local = not person.international  # local patients: Albanian, lek, one price per line (owner, 2026-12-11)
    language = "sq" if local else (person.preferred_language or "it")
    with override(language):
        title = _("Treatment quotation")
    version = QuotationVersion.objects.create(
        quotation=quotation, language=language, currency="ALL" if local else clinic.default_currency, title=title,
        valid_days=clinic.quote_validity_days, show_standard_prices=not local,  # the promotional layout: standard → promo
        # half at the first visit, half at the second (clinic's rule for patients who fly in)
        payment_plan=QuotationVersion.PaymentPlan.NONE if local else QuotationVersion.PaymentPlan.SPLIT,
    )
    # shortcut: the library texts have no Albanian version, so local preventivi start without them; add *_sq to
    # TextBlock when the clinic writes its Albanian terms.
    for order, block in enumerate(TextBlock.objects.filter(active=True, default_on=True).exclude(kind=TextBlock.Kind.CONSENT) if not local else []):
        QuotationText.objects.create(version=version, source=block, title=block.tr("title", language),
                                     body=block.tr("body", language), order=order)
    return version


def _next_order(version):
    last = version.lines.order_by("-order").values_list("order", flat=True).first()
    return 0 if last is None else last + 1


def add_service_line(version, service, quantity=1, option=None, visit_no=None, teeth=None):
    ensure_draft(version)
    teeth = teeth or []
    return QuotationLine.objects.create(
        version=version, service=service, option=option, visit_no=visit_no, teeth=teeth,
        name=service.tr("name", version.language), description=service.tr("description", version.language)[:300],
        quantity=len(teeth) or quantity, unit_price=list_price(service, version) or 0,
        standard_price=list_standard(service, version), is_included=service.included, order=_next_order(version),
    )


@transaction.atomic
def add_package(version, package, option=None):
    ensure_draft(version)
    return [add_service_line(version, pl.service, pl.quantity, option=option, visit_no=pl.visit_no)
            for pl in package.lines.select_related("service")]


@transaction.atomic
def add_custom_line(version, name, unit_price, quantity=1, visit_no=None, option=None, save_to_list=False):
    """A treatment typed by hand. Optionally saved to the price list for next time."""
    ensure_draft(version)
    service = None
    if save_to_list:
        eur_price = unit_price if version.currency == "EUR" else calc.rnd(unit_price / (version.rate_used or _rate()), "EUR")
        field = "name_it" if version.language == "it" else "name_en"
        service = Service.objects.create(**{"name_en": name, field: name}, price=eur_price)
    return QuotationLine.objects.create(
        version=version, service=service, option=option, visit_no=visit_no, name=name, quantity=quantity,
        unit_price=unit_price, order=_next_order(version),
    )


def _rate():
    rate = ExchangeRate.current()
    if rate is None:
        raise ValidationError(_("Add the EUR → ALL exchange rate in Settings first."))
    return rate.all_per_eur


def update_line(line, **fields):
    ensure_draft(line.version)
    for key, value in fields.items():
        setattr(line, key, value)
    if line.service_id:
        line.price_changed = line.unit_price != list_price(line.service, line.version)
    line.save()
    return line


def remove_line(line):
    ensure_draft(line.version)
    line.delete()


@transaction.atomic
def change_language(version, language):
    """Switch the preventiv language; lines and texts from the library follow, typed ones stay as written."""
    ensure_draft(version)
    old = version.language
    if old == language:
        return
    for line in version.lines.select_related("service"):
        if line.service and line.name == line.service.tr("name", old):
            line.name = line.service.tr("name", language)
            line.description = line.service.tr("description", language)[:300]
            line.save()
    from .templatetags.money import visit_label

    for text in version.texts.select_related("source"):
        if text.source and text.title == text.source.tr("title", old) and text.body == text.source.tr("body", old):
            text.title, text.body = text.source.tr("title", language), text.source.tr("body", language)
            text.save()
        elif not text.source and text.visit_no:  # a visit section without a library text: only its heading
            with override(old):
                old_label = str(visit_label(text.visit_no))
            if text.title == old_label:
                with override(language):
                    text.title = str(visit_label(text.visit_no))
                text.save()
    with override(old):
        old_default = _("Treatment quotation")
    if version.title == old_default:
        with override(language):
            version.title = _("Treatment quotation")
    version.language = language
    version.save()


@transaction.atomic
def change_currency(version, currency):
    """Convert every price with the frozen EUR→ALL rate. Never mixes currencies."""
    ensure_draft(version)
    if version.currency == currency:
        return
    rate = version.rate_used or _rate()
    for line in version.lines.all():
        for field in ("unit_price", "standard_price"):
            value = getattr(line, field)
            if value is not None:
                setattr(line, field, calc.rnd(value * rate, "ALL") if currency == "ALL" else calc.rnd(value / rate, "EUR"))
        line.save()
    for extra in version.extras.all():
        extra.amount = calc.rnd(extra.amount * rate, "ALL") if currency == "ALL" else calc.rnd(extra.amount / rate, "EUR")
        extra.save()
    for field in ("previous_quote_amount",):
        value = getattr(version, field)
        if value is not None:
            setattr(version, field, calc.rnd(value * rate, "ALL") if currency == "ALL" else calc.rnd(value / rate, "EUR"))
    if version.discount_type == "amount":
        version.discount_value = calc.rnd(version.discount_value * rate, "ALL") if currency == "ALL" else calc.rnd(version.discount_value / rate, "EUR")
    version.rate_used = rate
    version.currency = currency
    version.save()


def add_option(version, label):
    ensure_draft(version)
    order = version.options.count()
    return QuotationOption.objects.create(version=version, label=label, order=order)


def add_text(version, block=None, title="", body=""):
    ensure_draft(version)
    order = version.texts.count()
    if block is not None:
        title, body = block.tr("title", version.language), block.tr("body", version.language)
    return QuotationText.objects.create(version=version, source=block, title=title, body=body, order=order)


def suggested_texts(version, result):
    """Text blocks worth adding because the total passed their threshold (only a suggestion, spec §14)."""
    present = set(version.texts.exclude(source=None).values_list("source_id", flat=True))
    total_eur = result["highest_total"] if version.currency == "EUR" else result["highest_total"] / (version.rate_used or Decimal(1))
    clinic_threshold = ClinicSettings.get().included_services_threshold  # Settings: "suggest 'included services' above"
    suggested = []
    for b in TextBlock.objects.filter(active=True).filter(Q(suggest_above__isnull=False) | Q(kind=TextBlock.Kind.INCLUDED)):
        threshold = b.suggest_above if b.suggest_above is not None else clinic_threshold
        if b.pk not in present and threshold is not None and total_eur > threshold:
            suggested.append(b)
    return suggested


# ---------- Life cycle ----------

def check_ready(version, result=None):
    result = result or calc.compute(version)
    problems = []
    if not version.lines.exists():
        problems.append(_("Add at least one treatment."))
    if version.options.exists() and any(not r["lines"] for r in result["options"]):
        problems.append(_("Every option needs at least one treatment."))
    if not result["plan_ok"]:
        problems.append(_("The payment plan amounts must add up to the total."))
    return problems


@transaction.atomic
def mark_sent(version):
    """Lock this version and create its PDF: prices, texts, totals and the PDF can never change again."""
    from apps.people import services as people

    ensure_draft(version)
    result = calc.compute(version)
    problems = check_ready(version, result)
    if problems:
        raise ValidationError(problems)
    now = timezone.now()
    version.totals = calc.frozen(result)
    version.locked_at = version.sent_at = now
    version.valid_until = timezone.localdate() + timedelta(days=version.valid_days)
    version.status = QuotationVersion.Status.SENT
    version.save()
    from .pdf import store_pdf

    store_pdf(version)  # inside the same transaction: if the PDF fails, nothing is marked as sent
    for older in version.quotation.versions.exclude(pk=version.pk).filter(status=QuotationVersion.Status.SENT):
        older.status = QuotationVersion.Status.REPLACED
        older.save()

    person = version.quotation.person
    from apps.clinic.quote_queue import schedule
    days = 0 if schedule(version) else ClinicSettings.get().followup_after_quote_days
    if days:  # 0 = off (the clinic's choice since 2026-10-25: follow-ups are planned by hand)
        people.add_follow_up(person, timezone.localdate() + timedelta(days=days),
                             _("Preventiv %(ref)s sent: any questions?") % {"ref": version.display_ref},
                             rule_key=f"quote-sent:{version.pk}")
    lead = people.open_lead(person)
    early = {"new", "contacted", "info_sent", "follow_up"}
    if lead and lead.stage in early:
        people.change_stage(lead, "quote_sent", note=version.display_ref)
    return version


@transaction.atomic
def revise(version):
    """New draft version copied from this one. The old version stays exactly as it was."""
    quotation = version.quotation
    latest = quotation.versions.order_by("-version_no").first()
    if latest.pk != version.pk:
        raise ValidationError(_("Only the newest version can be revised."))
    if not version.is_locked:
        raise ValidationError(_("This version is still a draft; edit it directly."))
    return _copy(version, quotation, version.version_no + 1)


@transaction.atomic
def duplicate(version, person=None):
    """Copy as a brand-new preventiv (new reference), e.g. to reuse a previous plan."""
    person = person or version.quotation.person
    quotation = Quotation.objects.create(person=person, reference=next_reference(person), is_sample=person.is_sample)
    return _copy(version, quotation, 1)


def _copy(version, quotation, version_no):
    fields = ["language", "currency", "rate_used", "title", "subtitle", "summary", "valid_days", "discount_type",
              "discount_value", "previous_quote_amount", "show_standard_prices", "payment_plan", "installments", "notes",
              "internal_note"]
    new = QuotationVersion.objects.create(quotation=quotation, version_no=version_no,
                                          **{f: getattr(version, f) for f in fields})
    option_map = {}
    for opt in version.options.all():
        option_map[opt.pk] = QuotationOption.objects.create(version=new, label=opt.label, order=opt.order)
    for line in version.lines.all():
        QuotationLine.objects.create(
            version=new, option=option_map.get(line.option_id), service=line.service, name=line.name,
            description=line.description, teeth=line.teeth, visit_no=line.visit_no, quantity=line.quantity,
            unit_price=line.unit_price, standard_price=line.standard_price, is_included=line.is_included,
            price_changed=line.price_changed, order=line.order,
        )
    for extra in version.extras.all():
        QuotationExtra.objects.create(version=new, name=extra.name, amount=extra.amount, order=extra.order)
    for text in version.texts.all():
        QuotationText.objects.create(version=new, source=text.source, visit_no=text.visit_no, title=text.title,
                                     body=text.body, order=text.order)
    return new


def accept(version, accepted_on=None, option=None, note=""):
    """The patient said yes (by phone, WhatsApp or in person). No e-signature needed (spec §10)."""
    if version.status not in (QuotationVersion.Status.SENT, QuotationVersion.Status.EXPIRED):
        raise ValidationError(_("Only a sent preventiv can be accepted."))
    if version.options.exists() and (option is None or option.version_id != version.pk):
        raise ValidationError(_("Choose which option the patient accepted."))
    version.status = QuotationVersion.Status.ACCEPTED
    version.accepted_on = accepted_on or timezone.localdate()
    version.accepted_option = option
    version.decision_note = note[:250]
    version.save()
    return version


def decline(version, note=""):
    if version.status not in (QuotationVersion.Status.SENT, QuotationVersion.Status.EXPIRED):
        raise ValidationError(_("Only a sent preventiv can be declined."))
    version.status = QuotationVersion.Status.DECLINED
    version.decision_note = note[:250]
    version.save()
    return version


def expire_overdue():
    """Sent preventivs past their validity become Expired. Runs every night (and is safe to run any time)."""
    count = 0
    for version in QuotationVersion.objects.filter(status=QuotationVersion.Status.SENT, valid_until__lt=timezone.localdate()):
        version.status = QuotationVersion.Status.EXPIRED
        version.save()
        count += 1
    return count


def purge_deleted(now=None):
    """Remove preventivi deleted more than Quotation.KEPT_HOURS ago, with their versions and stored PDFs.
    Runs every 15 minutes. Visits that pointed to one simply lose the link."""
    cutoff = (now or timezone.now()) - timedelta(hours=Quotation.KEPT_HOURS)
    count = 0
    for quotation in Quotation.all_objects.filter(archived_at__lt=cutoff):
        files = [v.pdf for v in quotation.versions.all() if v.pdf]
        with transaction.atomic():
            quotation.hard_delete()
        for f in files:
            f.delete(save=False)
        count += 1
    return count


@transaction.atomic
def discard_draft(version):
    """A draft that was never sent can be thrown away; a first-version draft archives the whole preventiv."""
    ensure_draft(version)
    quotation = version.quotation
    if version.version_no == 1:
        quotation.archive()
    else:
        version.delete()
    return quotation


# ---------- One-page builder (A9c): the whole draft is saved in one step ----------

OPTION_LETTERS = ["A", "B", "C"]


def option_letter(version, option):
    """Options are shown as A / B / C in the simple builder, in their order."""
    if option is None:
        return ""
    ids = list(version.options.values_list("pk", flat=True))
    return OPTION_LETTERS[ids.index(option.pk)] if option.pk in ids[: len(OPTION_LETTERS)] else ""


@transaction.atomic
def save_builder(version, header, option_names, lines, texts, package=None, extras=None):
    """Apply everything from the one-page builder.

    header: dict of version fields (+ language, currency); option_names: {"A": "...", ...};
    lines: [{"id", "service", "name", "teeth", "quantity", "unit_price", "standard_price", "visit_no",
             "option" (letter), "is_included", "delete"}]; texts: [{"id", "title", "body", "visit_no", "delete"}];
    extras: [{"id", "name", "amount", "delete"}].
    """
    ensure_draft(version)
    language, currency = header.pop("language"), header.pop("currency")
    # the page's form may already have put the new values on the object: start from what is saved
    version.language, version.currency = type(version).objects.values_list("language", "currency").get(pk=version.pk)
    for field, value in header.items():
        setattr(version, field, value)
    version.save()

    # Options A/B/C: a name creates or renames; an empty name removes it (its treatments go to "all options").
    existing = list(version.options.all())
    options = {}
    for i, letter in enumerate(OPTION_LETTERS):
        name = (option_names.get(letter) or "").strip()
        current = existing[i] if i < len(existing) else None
        if name and current:
            if current.label != name:
                current.label = name[:120]
                current.save()
            options[letter] = current
        elif name:
            options[letter] = QuotationOption.objects.create(version=version, label=name[:120], order=i)
        elif current:
            for line in current.lines.all():
                line.option = None
                line.save()
            current.delete()

    for order, row in enumerate(lines):
        line = version.lines.filter(pk=row["id"]).first() if row.get("id") else None
        if row.get("delete"):
            if line:
                line.delete()
            continue
        service = row.get("service")
        teeth = row.get("teeth") or []
        quantity = row.get("quantity") or len(teeth) or 1
        option = options.get(row.get("option") or "")
        if line is None:
            if service is not None:
                line = add_service_line(version, service, quantity, option=option, visit_no=row.get("visit_no"), teeth=teeth)
            else:
                line = QuotationLine(version=version, name=row["name"], order=_next_order(version))
        if service is None and line.service_id:  # changed to "Write your own": the typed name, not the price list
            line.service = None
        if service is not None and line.service_id != service.pk:  # treatment changed on an existing row
            line.service = service
            line.name = service.tr("name", version.language)
            line.description = service.tr("description", version.language)[:300]
            line.is_included = service.included
            if row.get("unit_price") is None:
                row["unit_price"] = list_price(service, version)
            if row.get("standard_price") is None:
                row["standard_price"] = list_standard(service, version)
        if row.get("name"):
            line.name = row["name"][:200]
        line.teeth = teeth
        line.quantity = quantity
        line.visit_no = row.get("visit_no")
        line.option = option
        line.is_included = bool(row.get("is_included")) or (service is not None and service.included)
        if row.get("unit_price") is not None:
            line.unit_price = row["unit_price"]
        line.standard_price = row.get("standard_price")
        line.order = order
        line.price_changed = bool(line.service_id) and line.unit_price != list_price(line.service, version)
        line.save()

    if package is not None:
        add_package(version, package)

    for order, row in enumerate(extras or []):  # None = the page had no extras section; nothing changes
        extra = version.extras.filter(pk=row["id"]).first() if row.get("id") else None
        if row.get("delete"):
            if extra:
                extra.delete()
            continue
        extra = extra or QuotationExtra(version=version)
        extra.name, extra.amount, extra.order = row["name"][:200], row["amount"], order
        extra.save()

    for order, row in enumerate(texts):
        text = version.texts.filter(pk=row["id"]).first() if row.get("id") else None
        if row.get("delete"):
            if text:
                text.delete()
            continue
        if not (row.get("title") or "").strip() and not (row.get("body") or "").strip():
            continue
        text = text or QuotationText(version=version)
        text.title, text.body, text.visit_no, text.order = row.get("title", "")[:120], row.get("body", ""), row.get("visit_no"), order
        text.save()

    ensure_visit_texts(version)
    # Language and currency last: the page sends its rows back in the old language and currency, so everything is
    # saved as it was on the page first and then switched (library names and texts translated, prices converted).
    change_currency(version, currency)
    change_language(version, language)
    return version


def ensure_visit_texts(version):
    """Every visit that has treatments gets a section; its text comes from the library when one is set for that visit."""
    used = sorted({v for v in version.lines.values_list("visit_no", flat=True) if v})
    have = set(version.texts.exclude(visit_no=None).values_list("visit_no", flat=True))
    for visit in used:
        if visit in have:
            continue
        block = TextBlock.objects.filter(active=True, visit_no=visit).first()
        with override(version.language):
            from .templatetags.money import visit_label

            title = block.tr("title", version.language) if block else str(visit_label(visit))
        QuotationText.objects.create(version=version, source=block, visit_no=visit, title=title,
                                     body=block.tr("body", version.language) if block else "", order=visit)
