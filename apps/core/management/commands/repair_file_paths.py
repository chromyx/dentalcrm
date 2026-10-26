"""Find uploaded files the CRM can't open and put them back where it looks.

Why: while the storage address in the server settings ended with the bucket name
(https://<account>.r2.cloudflarestorage.com/ddc-private), every upload was saved one folder too deep,
under "ddc-private/…". Since the address is read correctly, those files are "missing". This command copies
each of them to its right place (the misplaced copy is left alone) and lists anything it could not find.

    python manage.py repair_file_paths          # show what it would do
    python manage.py repair_file_paths --apply  # do it
"""

from django.apps import apps
from django.core.management.base import BaseCommand
from django.db import models


def file_fields():
    for model in apps.get_models():
        for field in model._meta.get_fields():
            if isinstance(field, models.FileField):
                manager = getattr(model, "all_objects", model._default_manager)
                yield model, field, manager


class Command(BaseCommand):
    help = "Copy uploads saved under the bucket's own name back to where the CRM reads them."

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true", help="Copy the files (without it, only report).")

    def handle(self, *args, apply=False, **options):
        fixed = missing = fine = 0
        for model, field, manager in file_fields():
            storage = field.storage
            bucket = getattr(storage, "bucket_name", "") or ""
            for name in manager.exclude(**{field.name: ""}).values_list(field.name, flat=True).distinct():
                if storage.exists(name):
                    fine += 1
                    continue
                misplaced = f"{bucket}/{name}" if bucket else ""
                if misplaced and storage.exists(misplaced):
                    if apply:
                        with storage.open(misplaced, "rb") as src:
                            saved = storage.save(name, src)
                        if saved != name:
                            self.stderr.write(f"Could not put back {name} (saved as {saved}).")
                            continue
                    fixed += 1
                    self.stdout.write(f"{'put back' if apply else 'can put back'}: {name}")
                else:
                    missing += 1
                    self.stdout.write(f"not found anywhere: {model._meta.label}.{field.name} {name}")
        verb = "Put back" if apply else "Can put back"
        self.stdout.write(self.style.SUCCESS(f"{verb} {fixed} file(s); {fine} already fine; {missing} not found."))
        if fixed and not apply:
            self.stdout.write("Run again with --apply to do it.")
