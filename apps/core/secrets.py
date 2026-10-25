"""Encrypting integration secrets (e.g. the Meta access key) before they are stored in the database.

The key is derived from DJANGO_SECRET_KEY, so a copy of the database alone never reveals the secrets.
If DJANGO_SECRET_KEY is ever changed, the stored integration keys must simply be entered again.
"""

import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings


def _fernet():
    digest = hashlib.sha256(f"dentalcrm-integrations:{settings.SECRET_KEY}".encode()).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encrypt(text):
    return _fernet().encrypt(text.encode()).decode() if text else ""


def decrypt(token):
    if not token:
        return ""
    try:
        return _fernet().decrypt(token.encode()).decode()
    except InvalidToken:
        return ""  # the secret key changed: the integration asks for its key again
