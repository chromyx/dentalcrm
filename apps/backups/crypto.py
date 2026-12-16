"""Encrypt and decrypt backup files in chunks (large photo archives never have to fit in memory).

File format: b"DDCBK1" + repeated [4-byte length][Fernet token of up to 4 MB plaintext].
Fernet = AES-128-CBC + HMAC-SHA256; a tampered or wrong-key file fails loudly instead of restoring garbage.
"""

import struct

from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

MAGIC = b"DDCBK1"
CHUNK = 4 * 1024 * 1024


class BackupKeyError(Exception):
    pass


def _fernet(key=None):
    key = key or getattr(settings, "BACKUP_ENCRYPTION_KEY", "")
    if not key:
        raise ImproperlyConfigured("BACKUP_ENCRYPTION_KEY is not set. See docs/BACKUPS.md.")
    try:
        return Fernet(key.encode() if isinstance(key, str) else key)
    except (ValueError, TypeError) as exc:
        raise ImproperlyConfigured("BACKUP_ENCRYPTION_KEY is not a valid key. See docs/BACKUPS.md.") from exc


def encrypt_file(src, dst, key=None):
    f = _fernet(key)
    with open(src, "rb") as fin, open(dst, "wb") as fout:
        fout.write(MAGIC)
        while chunk := fin.read(CHUNK):
            token = f.encrypt(chunk)
            fout.write(struct.pack(">I", len(token)))
            fout.write(token)


def decrypt_file(src, dst, key=None):
    f = _fernet(key)
    with open(src, "rb") as fin, open(dst, "wb") as fout:
        if fin.read(len(MAGIC)) != MAGIC:
            raise BackupKeyError("This is not a backup file of this program.")
        while header := fin.read(4):
            (length,) = struct.unpack(">I", header)
            try:
                fout.write(f.decrypt(fin.read(length)))
            except InvalidToken as exc:
                raise BackupKeyError("Wrong encryption key, or the backup file is damaged.") from exc
