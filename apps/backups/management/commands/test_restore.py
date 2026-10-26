from django.core.management.base import BaseCommand, CommandError

from apps.backups.models import BackupRun
from apps.backups.service import restore_test


class Command(BaseCommand):
    help = "Restore the newest backup (or --backup ID) into a throw-away database and compare it. Never touches live data."

    def add_arguments(self, parser):
        parser.add_argument("--backup", type=int, help="Backup number (default: the newest good one).")

    def handle(self, *args, backup=None, **options):
        run = BackupRun.objects.get(pk=backup) if backup else None
        test = restore_test(run)
        if test.status != "ok":
            raise CommandError(f"Restore test failed: {test.error}")
        self.stdout.write(self.style.SUCCESS(
            f"Restore test OK: {test.tables_checked} tables and {test.files_checked} files match backup #{test.backup_id}."
        ))
