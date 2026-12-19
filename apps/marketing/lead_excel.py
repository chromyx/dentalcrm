"""Excel of every lead (the Owner's, Leads → Excel): one row per lead with what Meta sent, every form question in
its own column, and where the lead stands. The Owner ticks the columns and picks which leads. Never a campaign, ad set, ad, page or campaign-group name, and no prices
(clinic, 2026-10-28: the numbers are called one by one, not traced back to an ad)."""

import io

from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from apps.people.models import Lead, Person

from .services import EMAIL_WORDS, FIRST_NAME_WORDS, FULL_NAME_WORDS, LAST_NAME_WORDS, NOT_A_NAME, PHONE_WORDS, _find

NOTE_TITLE = "Answers from the Meta form:"


def question_name(key):
    """One readable name per question, however Meta spelled it: "di_quanti_denti_hai_bisogno?" and "Di quanti denti
    hai bisogno?" are both "Di quanti denti hai bisogno?"."""
    text = " ".join(key.replace("_", " ").split())
    return text[:1].upper() + text[1:]


def _answers(lead):
    """The lead's form answers by question name: kept on the lead since 2026-10-28; earlier leads have them in their
    Meta note."""
    raw = dict(lead.form_answers or {})
    if not raw:
        for note in lead.person.person_notes.all():
            if note.text.startswith((NOTE_TITLE, _(NOTE_TITLE))):
                for line in note.text.splitlines()[1:]:
                    key, sep, value = line.partition(": ")
                    if sep and value.strip():
                        raw[key.strip()] = value.strip()
    return {question_name(k): v for k, v in raw.items() if k.strip()}


def _readable(answer):
    """Meta sends picked options as keys ("tra_più_di_3_settimane"): shown as words ("tra più di 3 settimane")."""
    return answer.replace("_", " ") if answer and " " not in answer and "@" not in answer else answer


def _is(key, words, exclude=()):
    low = key.lower()
    return any(w in low for w in words) and not any(x in low for x in exclude)


def _own_column(key):
    """Questions that already have their own column (name, phone, email) are not repeated."""
    return (_is(key, FULL_NAME_WORDS + FIRST_NAME_WORDS + LAST_NAME_WORDS, NOT_A_NAME + EMAIL_WORDS + PHONE_WORDS)
            or _is(key, PHONE_WORDS, ("url",)) or _is(key, EMAIL_WORDS, ("url",)))


# Columns to tick before downloading, in file order; questions go after Email. All ticked at first.
COLUMNS = [("arrived", gettext_lazy("Arrived")), ("first_name", gettext_lazy("First name")), ("last_name", gettext_lazy("Last name")),
           ("typed", gettext_lazy("Name as typed")), ("phone", gettext_lazy("Phone")), ("email", gettext_lazy("Email")), ("nationality", gettext_lazy("Nationality")),
           ("platform", gettext_lazy("Facebook or Instagram")), ("source", gettext_lazy("Source")), ("stage", gettext_lazy("Stage")),
           ("preventiv", gettext_lazy("Preventiv")),
           ("contacted", gettext_lazy("Contact logged")), ("last_contact", gettext_lazy("Last contact")),
           ("old", gettext_lazy("Old lead")), ("older", gettext_lazy("Older lead")), ("tags", gettext_lazy("Tags")),
           ("exported", gettext_lazy("Already exported"))]
BEFORE_QUESTIONS = 6  # arrived … email
DATES = {"arrived", "last_contact", "exported"}
# How the columns are grouped on the export page
COLUMN_GROUPS = [(gettext_lazy("Contact"), ["arrived", "first_name", "last_name", "typed", "phone", "email", "nationality"]),
                 (gettext_lazy("Where they stand"), ["platform", "source", "stage", "preventiv", "contacted", "last_contact",
                                                     "old", "older", "tags", "exported"])]
EXPORTED = [("no", gettext_lazy("Not exported yet")), ("yes", gettext_lazy("Already exported"))]
PREVENTIV = [("none", gettext_lazy("No preventiv yet")), ("sent", gettext_lazy("Preventiv sent, no answer yet")),
             ("declined", gettext_lazy("Preventiv declined"))]
SORTS = [("newest", gettext_lazy("Newest first")), ("oldest", gettext_lazy("Oldest first")), ("name", gettext_lazy("Name A–Z"))]
ORDER = {"newest": ("-received_at", "-pk"), "oldest": ("received_at", "pk"),
         "name": ("person__last_name", "person__first_name", "received_at")}
# Which leads: everything, or one or more groups together
WHICH = [("all", gettext_lazy("All leads")), ("new", gettext_lazy("New, not contacted yet")), ("contacted", gettext_lazy("Contacted")),
         ("old", gettext_lazy("Old leads (before the CRM)")), ("older", gettext_lazy("Older leads (from your Meta files)")),
         ("lost", gettext_lazy("Lost"))]


def column_groups():
    """[(heading, [(key, label)])] for the export page."""
    labels = dict(COLUMNS)
    return [(heading, [(k, labels[k]) for k in keys]) for heading, keys in COLUMN_GROUPS]


def _many(value):
    """A filter given as one value or several: always a set; empty = no filter."""
    if value in (None, ""):
        return set()
    return {str(v) for v in value if str(v)} if isinstance(value, (list, tuple, set)) else {str(value)}


def filtered(which="all", start=None, end=None, source=(), group=(), nationality=(), not_exported=False, sort="oldest",
             people=(), preventiv=(), exported=(), owner=True):
    """The leads to export. Each filter takes several choices (any of them): groups of leads (see WHICH), sources,
    campaign groups ("other" = none) and nationalities; plus arrival dates and "not exported yet". Empty = everything."""
    from .models import CampaignGroup, MetaForm
    from .services import group_for

    qs = leads_for(which).order_by(*ORDER.get(sort, ORDER["oldest"]))
    if not owner:  # ID9: someone else with the export privilege never gets the Owner-only people
        qs = qs.filter(person__owner_only=False)
    if start:
        qs = qs.filter(received_at__date__gte=start)
    if end:
        qs = qs.filter(received_at__date__lte=end)
    sources = {int(s) for s in _many(source) if s.isdigit()}
    if sources:
        qs = qs.filter(source_id__in=sources)
    nationalities = _many(nationality)
    if nationalities:
        qs = qs.filter(person__nationality__in=nationalities)
    done = _many(exported) & {"yes", "no"}
    if not_exported:
        done = {"no"}
    if done == {"yes"}:  # people already in an earlier export
        qs = qs.filter(person__exported_at__isnull=False)
    elif done == {"no"}:
        qs = qs.filter(person__exported_at__isnull=True)
    wanted = _many(preventiv) & set(PREVENTIV_Q)
    if wanted:
        match = Q(pk__in=[])
        for key in wanted:
            match |= PREVENTIV_Q[key]
        qs = qs.filter(match).distinct()
    chosen = {int(p) for p in _many(people) if p.isdigit()}
    if chosen:  # picked one by one on the Leads list
        qs = qs.filter(person_id__in=chosen)
    leads = list(qs)
    group = _many(group)
    if group:
        key = _group_key()
        leads = [lead for lead in leads if key(lead) in group]
    return leads


def _group_key():
    """Lead → its campaign-group choice: a group's id (Deni, IT), else "form:<id>" for its own form, else "other"."""
    from .models import CampaignGroup, MetaForm
    from .services import group_for

    groups = list(CampaignGroup.objects.all())
    forms = dict(MetaForm.objects.values_list("form_id", "name"))

    def key(lead):
        found = group_for(lead.campaign_name, lead.adset_name, lead.ad_name, forms.get(lead.form_id, ""), groups=groups)
        return str(found.pk) if found else (f"form:{lead.form_id}" if lead.form_id else "other")
    return key


def group_choices():
    """[(value, label, leads)] for the export's campaign filter: the groups first, then every other campaign by its
    form, then leads with no form at all."""
    from collections import Counter

    from .models import CampaignGroup, MetaForm

    key = _group_key()
    counts = Counter(key(lead) for lead in Lead.with_older.only("campaign_name", "adset_name", "ad_name", "form_id"))
    forms = dict(MetaForm.objects.values_list("form_id", "name"))
    out = [(str(g.pk), g.name, counts.get(str(g.pk), 0)) for g in CampaignGroup.objects.all()]
    others = [(k, _("Form: %(name)s") % {"name": forms.get(k[5:], k[5:])}, n) for k, n in counts.items() if k.startswith("form:")]
    out += sorted(others, key=lambda row: -row[2])
    if counts.get("other"):
        out.append(("other", _("No campaign"), counts["other"]))
    return out


GROUPS = {
    "new": Q(converted_at__isnull=True, stage=Lead.Stage.NEW, person__last_contacted_at__isnull=True, is_old=False, is_older=False),
    "contacted": Q(converted_at__isnull=True, person__last_contacted_at__isnull=False, is_older=False) & ~Q(stage=Lead.Stage.LOST),
    "old": Q(is_old=True), "older": Q(is_older=True), "lost": Q(stage=Lead.Stage.LOST),
}
PREVENTIV_Q = {
    "none": ~Q(person__quotations__versions__sent_at__isnull=False),
    "sent": Q(person__quotations__versions__status__in=["sent", "expired"]),
    "declined": Q(person__quotations__versions__status="declined"),
}


def leads_for(which):
    """One group of leads or several together (any of them); "all" or nothing = every lead. Never a patient or
    someone who accepted a preventiv: they are customers, not people to call."""
    qs = (Lead.with_older.select_related("person", "source").prefetch_related("person__person_notes", "person__tags")
          .filter(converted_at__isnull=True, person__patient__isnull=True)
          .exclude(person__quotations__versions__status="accepted"))
    chosen = _many(which)
    if chosen and "all" not in chosen:
        match = Q(pk__in=[])
        for key in chosen & set(GROUPS):
            match |= GROUPS[key]
        qs = qs.filter(match)
    return qs.order_by("received_at", "pk")


def questions_of(leads):
    """Every form question asked, in the order first met (name, phone and email have their own columns)."""
    found = []
    for lead in leads:
        for key in _answers(lead):
            if key not in found and not _own_column(key):
                found.append(key)
    return found


def _value(key, lead, answers, typed):
    person = lead.person
    yes = lambda flag: _("yes") if flag else _("no")  # noqa: E731
    return {
        "arrived": lambda: timezone.localtime(lead.received_at).replace(tzinfo=None),
        "first_name": lambda: person.first_name, "last_name": lambda: person.last_name, "typed": lambda: typed,
        "phone": lambda: person.phone, "email": lambda: person.email, "nationality": lambda: person.nationality,
        "platform": lambda: {"ig": "Instagram", "fb": "Facebook"}.get(lead.platform, ""),
        "source": lambda: str(lead.source) if lead.source else "", "stage": lambda: lead.get_stage_display(),
        "contacted": lambda: yes(person.last_contacted_at),
        "last_contact": lambda: timezone.localtime(person.last_contacted_at).replace(tzinfo=None) if person.last_contacted_at else None,
        "old": lambda: yes(lead.is_old), "older": lambda: yes(lead.is_older),
        "tags": lambda: ", ".join(str(t.label) for t in person.tags.all()),
        "exported": lambda: timezone.localtime(person.exported_at).replace(tzinfo=None) if person.exported_at else _("no"),
        "preventiv": lambda: getattr(lead, "preventiv_sent", None) or _("no"),
    }[key]()


def workbook(which="all", columns=None, questions=None, **filters):
    """The Excel: the chosen leads (filters as in `filtered`), the ticked columns (None = all) and questions (None = all)."""
    leads = filtered(which, **filters)
    from apps.quotations.models import QuotationVersion

    sent = {}  # person → their latest sent preventiv: "Declined 12.10.2026"
    for v in (QuotationVersion.objects.filter(quotation__person_id__in={lead.person_id for lead in leads}, sent_at__isnull=False)
              .select_related("quotation").order_by("sent_at")):
        sent[v.quotation.person_id] = f"{v.get_status_display()} {timezone.localtime(v.sent_at):%d.%m.%Y}"
    asked = questions_of(leads)
    asked = [q for q in asked if questions is None or q in questions]
    chosen = [(k, label) for k, label in COLUMNS if columns is None or k in columns]
    first = [c for c in chosen if [k for k, _l in COLUMNS].index(c[0]) < BEFORE_QUESTIONS]
    rest = [c for c in chosen if c not in first]
    head = [str(label) for _k, label in first] + asked + [str(label) for _k, label in rest]

    book = Workbook()
    sheet = book.active
    sheet.title = _("Leads")
    sheet.append(head)
    for lead in leads:
        answers = _answers(lead)
        typed = answers.get(_find({k.lower(): v for k, v in answers.items()}, FULL_NAME_WORDS, NOT_A_NAME) or "", "") \
            or lead.person.social_handle
        lead.preventiv_sent = sent.get(lead.person_id)
        sheet.append([_value(k, lead, answers, typed) for k, _l in first]
                     + [_readable(answers.get(q, "")) for q in asked]
                     + [_value(k, lead, answers, typed) for k, _l in rest])
    # what people typed in a public form is text, never a formula ("=HYPERLINK(...)" stays words, nothing runs)
    for row in sheet.iter_rows():
        for cell in row:
            if isinstance(cell.value, str) and cell.value[:1] in ("=", "+", "-", "@"):
                cell.data_type = "s"
    # readable straight away: bold heading row that stays put, dates as dates, sensible widths
    for cell in sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="7A5560")
        cell.alignment = Alignment(wrap_text=True, vertical="top")
    sheet.freeze_panes = "B2"
    if len(leads):
        sheet.auto_filter.ref = sheet.dimensions
    keys = [k for k, _l in first] + [None] * len(asked) + [k for k, _l in rest]
    for index, key in enumerate(keys, start=1):
        if key in DATES:
            for row in sheet.iter_rows(min_row=2, min_col=index, max_col=index):
                row[0].number_format = "DD.MM.YYYY HH:MM"
    for index, title in enumerate(head, start=1):
        sheet.column_dimensions[get_column_letter(index)].width = min(max(len(str(title)), 12) + 2, 40)
    out = io.BytesIO()
    book.save(out)
    out.seek(0)
    # everyone in this file is now exported (the column above showed the export before this one)
    Person.all_objects.filter(pk__in={lead.person_id for lead in leads}).update(exported_at=timezone.now())
    return out, len(leads)
