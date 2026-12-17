"""Remove every record marked as sample data, across all apps, before real patients are entered (spec §26)."""

from django.apps import apps
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models.deletion import ProtectedError


def sample_models():
    return [m for m in apps.get_models() if any(f.name == "is_sample" for f in m._meta.concrete_fields)]


class Command(BaseCommand):
    help = "Permanently delete all records marked is_sample=True. Real records are never touched."

    def add_arguments(self, parser):
        parser.add_argument("--yes", action="store_true", help="Confirm the deletion.")

    def handle(self, *args, **options):
        models = sample_models()
        counts = {m._meta.label: m._base_manager.filter(is_sample=True).count() for m in models}
        total = sum(counts.values())
        for label, count in counts.items():
            if count:
                self.stdout.write(f"{label}: {count}")
        if not total:
            self.stdout.write("No sample data found.")
            return
        if not options["yes"]:
            raise CommandError(f"{total} sample records found. Run again with --yes to delete them.")

        with transaction.atomic():
            # A receipt has no sample label of its own and protects its visit: a sample visit's receipt goes first.
            apps.get_model("clinic", "Receipt").objects.filter(visit__is_sample=True).delete()
            remaining = list(models)
            for _ in range(len(models) + 1):  # retry order until protected links are cleared
                blocked = []
                for model in remaining:
                    try:
                        with transaction.atomic():
                            model._base_manager.filter(is_sample=True).delete()  # deletions are audited
                    except ProtectedError:
                        blocked.append(model)
                if not blocked:
                    break
                remaining = blocked
            else:
                raise CommandError("Some sample records are still linked to real records; nothing was deleted.")
        self.stdout.write(self.style.SUCCESS(f"Deleted {total} sample records."))
