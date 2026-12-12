from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils.translation import gettext_lazy as _


class User(AbstractUser):
    """The clinic's login account.

    Release 1 uses a single shared administrator login (spec §3). Having our own user model from the
    first migration means individual staff accounts and roles can be added later without a redesign.
    """

    class Role(models.TextChoices):
        OWNER = "owner", _("Owner")
        ADMIN = "admin", _("Admin")
        STAFF = "staff", _("Staff")

    # What the person may do at the clinic (KT3). Django's own is_staff / is_superuser are kept for platform people
    # (Kartela's support): only they open Django's technical admin site.
    role = models.CharField(_("role"), max_length=10, choices=Role.choices, default=Role.STAFF, db_default=Role.STAFF)

    class Meta:
        db_table = "accounts_user"

    @property
    def is_owner(self):
        """Everything: users, Meta, Google, backups, history, every download."""
        return self.role == self.Role.OWNER

    @property
    def is_admin(self):
        """Admin or Owner: the whole clinic except the Owner's own pages."""
        return self.role in (self.Role.OWNER, self.Role.ADMIN)

    def save(self, *args, **kwargs):
        # A login made the old way (createsuperuser, ensure_admin, a staff flag) gets the matching role once.
        if self._state.adding and self.role == self.Role.STAFF and (self.is_superuser or self.is_staff):
            self.role = self.Role.OWNER if self.is_superuser else self.Role.ADMIN
        super().save(*args, **kwargs)
