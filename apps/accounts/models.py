from django.contrib.auth.models import AbstractUser


class User(AbstractUser):
    """The clinic's login account.

    Release 1 uses a single shared administrator login (spec §3). Having our own user model from the
    first migration means individual staff accounts and roles can be added later without a redesign.
    """

    class Meta:
        db_table = "accounts_user"
