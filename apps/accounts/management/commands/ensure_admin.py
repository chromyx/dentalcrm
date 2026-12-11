"""Create the shared administrator from environment variables, for hosting where an interactive
`createsuperuser` is not available. There is deliberately no default password (spec §3)."""

import os

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Create the admin from DJANGO_ADMIN_USERNAME / DJANGO_ADMIN_PASSWORD if it does not exist yet."

    def handle(self, *args, **options):
        username = os.environ.get("DJANGO_ADMIN_USERNAME", "").strip()
        password = os.environ.get("DJANGO_ADMIN_PASSWORD", "")
        email = os.environ.get("DJANGO_ADMIN_EMAIL", "")
        User = get_user_model()
        if not username or not password:
            # Safe to run on every deploy: once an administrator exists (and the password was removed from the
            # environment, as it should be), there is nothing to do.
            if User.objects.filter(role__in=("owner", "admin"), is_active=True).exists():
                self.stdout.write("An administrator already exists; nothing to do.")
                return
            raise CommandError("No administrator yet: set DJANGO_ADMIN_USERNAME and DJANGO_ADMIN_PASSWORD first.")

        if User.objects.filter(username=username).exists():
            self.stdout.write(f"Admin '{username}' already exists; nothing changed.")
            return

        user = User(username=username, email=email, role="owner", is_staff=True, is_superuser=True)  # the clinic's Owner, and us
        try:
            validate_password(password, user)
        except ValidationError as exc:
            raise CommandError("Password rejected: " + " ".join(exc.messages)) from exc
        user.set_password(password)
        user.save()
        self.stdout.write(self.style.SUCCESS(f"Admin '{username}' created. Remove the password from the environment now."))
