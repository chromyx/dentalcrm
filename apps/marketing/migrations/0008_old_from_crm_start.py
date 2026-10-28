from django.db import migrations


def crm_start(apps, schema_editor):
    """Old = arrived before the CRM started (clinic, 2026-10-28). The first cut-off was taken from the oldest lead in
    the CRM, but by then the 2-minute sync (window raised to 90 days by 0006) had already brought older leads in, so
    nothing came out Old. The real start: the oldest lead the CRM had stored before 0006 was applied. Every Meta lead
    received before it is marked Old (tag "Old" when all of that person's leads are Old)."""
    from django.db.migrations.recorder import MigrationRecorder

    Lead = apps.get_model("people", "Lead")
    Tag = apps.get_model("core", "Tag")
    MetaConnection = apps.get_model("marketing", "MetaConnection")
    record = MigrationRecorder.Migration.objects.filter(app="marketing", name="0006_every_lead").first()
    meta = Lead.objects.filter(external_id__startswith="meta:", archived_at__isnull=True)
    before = meta.filter(created_at__lt=record.applied) if record else meta
    first = before.order_by("received_at").first()
    if first is None:
        return
    conn = MetaConnection.objects.filter(pk=1).first()
    if conn is not None:
        conn.old_before = first.received_at
        conn.save(update_fields=["old_before"])
    old = meta.filter(received_at__lt=first.received_at, is_older=False)
    old.update(is_old=True)
    tag = None
    for lead in old.select_related("person"):
        if not Lead.objects.filter(person_id=lead.person_id, is_old=False, archived_at__isnull=True).exists():
            tag = tag or Tag.objects.get_or_create(name="Old")[0]
            lead.person.tags.add(tag)


class Migration(migrations.Migration):
    dependencies = [("marketing", "0007_form_counts"), ("people", "0012_nationality_from_phone"), ("core", "0011_lead_stale_one_day")]

    operations = [migrations.RunPython(crm_start, migrations.RunPython.noop)]
