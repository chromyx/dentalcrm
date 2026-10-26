from django.core.management.base import BaseCommand, CommandError

from apps.backups.service import run_backup


class Command(BaseCommand):
    help = "Make an encrypted backup of the database and private files now (normally automatic every night)."

    def add_arguments(self, parser):
        parser.add_argument("--kind", choices=["manual", "daily", "monthly"], default="manual")

    def handle(self, *args, kind, **options):
        run = run_backup(kind)
        if run.status != "ok":
            raise CommandError(f"Backup failed: {run.error}")
        self.stdout.write(self.style.SUCCESS(
            f"Backup #{run.pk} OK and verified: {run.folder} ({run.total_bytes / 1e6:.1f} MB, {run.media_files} files)."
        ))
