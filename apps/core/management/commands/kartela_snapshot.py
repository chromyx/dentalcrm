"""P2f: `python manage.py kartela_snapshot > before.json`, change the package (e.g. Pilot 001: Pro, €0, every module),
then `kartela_snapshot > after.json` and compare: every table must keep the same number of rows. READ ONLY: counts
per table (the same map as Settings → Data), no names, no amounts. Use a test copy; DREAM only with the owner's
approval, never as a test on the live site."""

import json

from django.core.management.base import BaseCommand

from apps.core.exports import project_models

# the package and dates themselves change on purpose; the history records the change
SKIP = {"core.clinicpackage", "core.subscription", "core.managedclinic", "audit.auditlog"}


def snapshot():
    """{"app.model": {"rows", "archived"}} for every table of the clinic's data."""
    out = {}
    for model in project_models():
        label = model._meta.label_lower
        if label in SKIP or model._meta.app_label in ("backups", "accounts"):
            continue
        manager = getattr(model, "all_objects", None) or model._default_manager
        archived = (manager.filter(archived_at__isnull=False).count()
                    if any(f.name == "archived_at" for f in model._meta.fields) else 0)
        out[label] = {"rows": manager.count(), "archived": archived}
    return out


class Command(BaseCommand):
    help = "Read-only: rows per table as JSON, to compare a copy before and after a package change."

    def add_arguments(self, parser):
        parser.add_argument("--compare", help="A JSON file written earlier by this command: print only what differs.")

    def handle(self, *args, compare=None, **options):
        now = snapshot()
        if not compare:
            self.stdout.write(json.dumps(now, indent=1, sort_keys=True))
            return
        with open(compare, encoding="utf-8") as f:
            before = json.load(f)
        changed = {k: {"before": before.get(k), "after": now.get(k)} for k in sorted(set(before) | set(now))
                   if before.get(k) != now.get(k)}
        self.stdout.write(json.dumps(changed, indent=1) if changed else "Same rows in every table.")
