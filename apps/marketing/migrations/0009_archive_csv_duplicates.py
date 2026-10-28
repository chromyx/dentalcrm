from django.db import migrations
from django.utils import timezone


def archive_copies(apps, schema_editor):
    """Leads imported twice (2026-10-28): Meta's CSV files carry other lead IDs than Meta's API, so the CSV import
    added a second lead for leads already in the CRM. Same person + same arrival second = the same lead: the first one
    stored is kept (it has the contacts and stage), it gets the copy's form answers if it had none, and the copy is
    archived (hidden everywhere, nothing deleted). A doubled "Answers from the Meta form" note is archived too."""
    Lead = apps.get_model("people", "Lead")
    Note = apps.get_model("people", "Note")
    now = timezone.now()
    seen = {}
    for lead in Lead.objects.filter(archived_at__isnull=True, external_id__startswith="meta:").order_by("pk"):
        key = (lead.person_id, lead.received_at.replace(microsecond=0))
        kept = seen.get(key)
        if kept is None:
            seen[key] = lead
            continue
        if lead.form_answers and not kept.form_answers:
            kept.form_answers = lead.form_answers
            kept.save(update_fields=["form_answers"])
        lead.archived_at = now
        lead.save(update_fields=["archived_at"])
    notes = {}
    for note in Note.objects.filter(archived_at__isnull=True).order_by("pk"):
        key = (note.person_id, note.text.strip())
        if key in notes:
            note.archived_at = now
            note.save(update_fields=["archived_at"])
        else:
            notes[key] = note.pk


class Migration(migrations.Migration):
    dependencies = [("marketing", "0008_old_from_crm_start")]

    operations = [migrations.RunPython(archive_copies, migrations.RunPython.noop)]
