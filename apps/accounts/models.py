from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils import timezone
from django.utils.crypto import salted_hmac


class User(AbstractUser):
    """The clinic's login account.

    Release 1 uses a single shared administrator login (spec §3). Having our own user model from the
    first migration means individual staff accounts and roles can be added later without a redesign.
    """

    sessions_revoked_at = models.DateTimeField(null=True, editable=False)
    # The address the person confirmed with a link; "Forgot password?" mails only a confirmed address.
    email_confirmed = models.EmailField(blank=True, editable=False)

    @property
    def email_verified(self):
        return bool(self.email) and self.email.lower() == self.email_confirmed.lower()

    def save(self, *args, **kwargs):
        fields = kwargs.get("update_fields")
        if self.pk and not self.is_active and (fields is None or "is_active" in fields):
            self.sessions_revoked_at = timezone.now()
            if fields is not None:
                kwargs["update_fields"] = {*fields, "sessions_revoked_at"}
        super().save(*args, **kwargs)

    def _get_session_auth_hash(self, secret=None):
        """Keep existing sessions valid until the owner revokes this account's access."""
        base = super()._get_session_auth_hash(secret)
        if self.sessions_revoked_at is None:
            return base
        return salted_hmac("accounts.session", str(self.sessions_revoked_at.timestamp()),
                           secret=base, algorithm="sha256").hexdigest()

    class Meta:
        db_table = "accounts_user"
        # ID9: exceptional actions the Owner grants per person (apps/accounts/privileges.py); the Owner has them all
        permissions = [
            ("refunds", "Give a patient's unused credit back"),
            ("closed_day", "Change or remove a saved payment, also on a closed day"),
            ("merge", "Merge two patient files"),
            ("export", "Download exports"),
            ("schedule", "Book outside a doctor's hours for the doctor"),
        ]
