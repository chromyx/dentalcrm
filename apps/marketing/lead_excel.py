"""Excel of every lead (the Owner's, Leads → Excel): one row per lead with what Meta sent, every form question in
its own column, and where the lead stands. Never the campaign, ad set or ad name, and no prices (clinic, 2026-10-28)."""

import io

from django.utils import timezone
from django.utils.translation import gettext as _
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from apps.people.models import Lead

from .models import CampaignGroup, MetaForm
from .services import (EMAIL_WORDS, FIRST_NAME_WORDS, FULL_NAME_WORDS, LAST_NAME_WORDS, NOT_A_NAME, PHONE_WORDS, _find,
                       group_for)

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


def workbook():
    leads = list(Lead.all_objects.select_related("person", "source").prefetch_related("person__person_notes", "person__tags")
                 .order_by("received_at", "pk"))
    pages = dict(MetaForm.objects.values_list("form_id", "page_name"))
    form_names = dict(MetaForm.objects.values_list("form_id", "name"))
    groups = list(CampaignGroup.objects.all())
    rows, questions = [], []
    for lead in leads:
        answers = _answers(lead)
        for key in answers:
            if key not in questions and not _own_column(key):
                questions.append(key)
        typed = answers.get(_find({k.lower(): v for k, v in answers.items()}, FULL_NAME_WORDS, NOT_A_NAME) or "", "")
        group = group_for(lead.campaign_name, lead.adset_name, lead.ad_name, form_names.get(lead.form_id, ""), groups=groups)
        rows.append((lead, answers, typed or lead.person.social_handle, pages.get(lead.form_id) or (group.name if group else "")))

    book = Workbook()
    sheet = book.active
    sheet.title = _("Leads")
    head = [_("Arrived"), _("First name"), _("Last name"), _("Name as typed"), _("Phone"), _("Email"),
            *questions, _("Page"), _("Facebook or Instagram"), _("Source"), _("Stage"), _("Contact logged"), _("Last contact"),
            _("Became patient"), _("Old lead"), _("Tags")]
    sheet.append(head)
    for lead, answers, typed, page in rows:
        person = lead.person
        platform = {"ig": "Instagram", "fb": "Facebook"}.get(lead.platform, "")
        sheet.append([
            timezone.localtime(lead.received_at).replace(tzinfo=None), person.first_name, person.last_name, typed,
            person.phone, person.email, *[_readable(answers.get(q, "")) for q in questions], page, platform,
            str(lead.source) if lead.source else "", lead.get_stage_display(), _("yes") if person.last_contacted_at else _("no"),
            timezone.localtime(person.last_contacted_at).replace(tzinfo=None) if person.last_contacted_at else None,
            _("yes") if lead.converted_at else _("no"), _("yes") if lead.is_old else _("no"),
            ", ".join(str(t.label) for t in person.tags.all()),
        ])
    # readable straight away: bold heading row that stays put, dates as dates, sensible widths
    for cell in sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="7A5560")
        cell.alignment = Alignment(wrap_text=True, vertical="top")
    sheet.freeze_panes = "B2"
    sheet.auto_filter.ref = sheet.dimensions
    for column in (1, len(head) - 3):  # Arrived, Last contact
        for row in sheet.iter_rows(min_row=2, min_col=column, max_col=column):
            row[0].number_format = "DD.MM.YYYY HH:MM"
    for index, title in enumerate(head, start=1):
        sheet.column_dimensions[get_column_letter(index)].width = min(max(len(str(title)), 12) + 2, 40)
    out = io.BytesIO()
    book.save(out)
    out.seek(0)
    return out, len(rows)
