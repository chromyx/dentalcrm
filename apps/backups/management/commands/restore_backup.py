"""Disaster recovery: restore a backup into an EMPTY database. See docs/BACKUPS.md for the full procedure."""

from django.core.management.base import BaseCommand, CommandError
from django.db import connection

from apps.backups.models import BackupRun
from apps.backups.service import restore


class Command(BaseCommand):
    help = "Restore a backup (by number, or by --folder when the database is lost) into an empty database."

    def add_arguments(self, parser):
        parser.add_argument("backup", type=int, nargs="?", help="Backup number from Settings > Backups.")
        parser.add_argument("--folder", help="Backup folder in the backup storage, e.g. daily/20261025-023000-41 "
                                             "(use this when the database with the backup list is gone).")
        parser.add_argument("--database", required=True, help="Name of an EMPTY database on the same server.")
        parser.add_argument("--media-dir", help="Empty folder for the restored private files.")
        parser.add_argument("--into-private-storage", action="store_true",
                            help="Disaster recovery: also copy the files into the private storage (only files that are missing).")

    def handle(self, *args, backup=None, folder=None, database, media_dir=None, into_private_storage=False, **options):
        if folder:
            run = BackupRun(folder=folder.strip("/"))  # not saved: only its folder is needed
        else:
            run = BackupRun.objects.filter(pk=backup).first() if backup else None
            if run is None or run.status != "ok":
                raise CommandError("Give a successful backup number, or --folder.")
        if not media_dir and not into_private_storage:
            raise CommandError("Give --media-dir, --into-private-storage, or both.")
        files = restore(run, {**connection.settings_dict, "NAME": database}, media_dir, into_private_storage)
        self.stdout.write(self.style.SUCCESS(f"Restored database '{database}' and {files} files from {run.folder}."))
