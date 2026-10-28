"""Excel of every lead (the Owner's, Leads → Excel): one row per lead with what Meta sent, every form question in
its own column, and where the lead stands. The Owner ticks the columns and picks which leads. Never a campaign, ad set, ad, page or campaign-group name, and no prices
(clinic, 2026-10-28: the numbers are called one by one, not traced back to an ad)."""

import io

from django.utils import timezone
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from apps.people.models import Lead

from .services import EMAIL_WORDS, FIRST_NAME_WORDS, FULL_NAME_WORDS, LAST_NAME_WORDS, NOT_A_NAME, PHONE_WORDS, _find

NOTE_TITLE = "Answers from the Meta form:"


def _answers(lead):
    """The lead's form answers: kept on the lead since 2026-10-28; earlier leads have them in their Meta note."""
    if lead.form_answers:
        return dict(lead.form_answers)
    out = {}
    for note in lead.person.person_notes.all():
        if note.text.startswith((NOTE_TITLE, _(NOTE_TITLE))):
            for line in note.text.splitlines()[1:]:
                key, sep, value = line.partition(": ")
                if sep and value.strip():
                    out[key.strip()] = value.strip()
    return out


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
           ("contacted", gettext_lazy("Contact logged")), ("last_contact", gettext_lazy("Last contact")), ("patient", gettext_lazy("Became patient")),
           ("old", gettext_lazy("Old lead")), ("older", gettext_lazy("Older lead")), ("tags", gettext_lazy("Tags"))]
BEFORE_QUESTIONS = 6  # arrived … email
DATES = {"arrived", "last_contact"}
# Which leads: everything, or one group
WHICH = [("all", gettext_lazy("All leads")), ("new", gettext_lazy("New, not contacted yet")), ("contacted", gettext_lazy("Contacted")),
         ("old", gettext_lazy("Old leads (before the CRM)")), ("older", gettext_lazy("Older leads (from your Meta files)")),
         ("patients", gettext_lazy("Became patients")), ("lost", gettext_lazy("Lost"))]


def filtered(which="all", start=None, end=None, source="", group="", nationality=""):
    """The leads to export: one group (see WHICH), arrived between two days, from one source, one campaign group
    ("other" = none) and one nationality. Empty filters keep everything."""
    from .models import CampaignGroup, MetaForm
    from .services import group_for

    qs = leads_for(which)
    if start:
        qs = qs.filter(received_at__date__gte=start)
    if end:
        qs = qs.filter(received_at__date__lte=end)
    if source.isdigit():
        qs = qs.filter(source_id=int(source))
    if nationality:
        qs = qs.filter(person__nationality=nationality)
    leads = list(qs)
    if group:
        groups = list(CampaignGroup.objects.all())
        forms = dict(MetaForm.objects.values_list("form_id", "name"))
        def name(lead):
            found = group_for(lead.campaign_name, lead.adset_name, lead.ad_name, forms.get(lead.form_id, ""), groups=groups)
            return str(found.pk) if found else "other"
        leads = [lead for lead in leads if name(lead) == group]
    return leads


def leads_for(which):
    qs = Lead.with_older.select_related("person", "source").prefetch_related("person__person_notes", "person__tags")
    qs = {"new": qs.filter(converted_at__isnull=True, stage=Lead.Stage.NEW, person__last_contacted_at__isnull=True,
                           is_old=False, is_older=False),
          "contacted": qs.filter(converted_at__isnull=True, person__last_contacted_at__isnull=False, is_older=False)
                         .exclude(stage=Lead.Stage.LOST),
          "old": qs.filter(is_old=True), "older": qs.filter(is_older=True),
          "patients": qs.filter(converted_at__isnull=False), "lost": qs.filter(stage=Lead.Stage.LOST)}.get(which, qs)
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
        "patient": lambda: yes(lead.converted_at), "old": lambda: yes(lead.is_old), "older": lambda: yes(lead.is_older),
        "tags": lambda: ", ".join(str(t.label) for t in person.tags.all()),
    }[key]()


def workbook(which="all", columns=None, questions=None, **filters):
    """The Excel: the chosen leads (filters as in `filtered`), the ticked columns (None = all) and questions (None = all)."""
    leads = filtered(which, **filters)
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
        sheet.append([_value(k, lead, answers, typed) for k, _l in first]
                     + [_readable(answers.get(q, "")) for q in asked]
                     + [_value(k, lead, answers, typed) for k, _l in rest])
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
    return out, len(leads)
