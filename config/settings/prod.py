"""Production (Hetzner server managed by Coolify, docs/DEPLOY.md). Completed in step A11; these are the safe defaults already enforced."""

from .base import *  # noqa: F403

DEBUG = False

SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = True
# The container's own health check calls /health/ over plain HTTP inside the server; everything else goes to HTTPS.
SECURE_REDIRECT_EXEMPT = [r"^health/$"]
# ...and it asks for "localhost". That name only exists inside the container (port 8000 is never published),
# so allowing it lets the health check through without opening anything to the outside.
ALLOWED_HOSTS = [*ALLOWED_HOSTS, "localhost"]  # noqa: F405
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_HSTS_SECONDS = 60 * 60 * 24 * 30
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"

def _endpoint(url):
    """Only the scheme and host. Cloudflare shows its S3 address with the bucket name on the end
    (https://<account>.r2.cloudflarestorage.com/ddc-private); pasted as it is, every request would ask for the
    bucket twice and fail with "NoSuchKey"."""
    from urllib.parse import urlsplit

    parts = urlsplit(url.strip())
    return f"{parts.scheme}://{parts.netloc}" if parts.scheme and parts.netloc else url


def _bucket(prefix, overwrite=False):
    """A private S3-compatible bucket (Cloudflare R2, Backblaze B2...). Files are never public: the app streams them
    after checking the login, and any signed link expires after 5 minutes."""
    return {
        "BACKEND": "storages.backends.s3.S3Storage",
        "OPTIONS": {
            "bucket_name": env(f"{prefix}_BUCKET").strip(),  # noqa: F405
            "endpoint_url": _endpoint(env(f"{prefix}_ENDPOINT_URL")),  # noqa: F405
            "access_key": env(f"{prefix}_ACCESS_KEY_ID"),  # noqa: F405
            "secret_key": env(f"{prefix}_SECRET_ACCESS_KEY"),  # noqa: F405
            "region_name": env(f"{prefix}_REGION", default="auto"),  # noqa: F405
            "default_acl": None, "querystring_auth": True, "querystring_expire": 300,
            "file_overwrite": overwrite, "signature_version": "s3v4",
        },
    }


STORAGES = {
    **STORAGES,  # noqa: F405
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}
if env("PRIVATE_STORAGE_BUCKET", default=""):  # noqa: F405
    STORAGES["private"] = _bucket("PRIVATE_STORAGE")
if env("BACKUP_STORAGE_BUCKET", default=""):  # noqa: F405
    # Backup copies are named by their own content, so overwriting is harmless. It also spares a "does it exist?"
    # request per file: Backblaze B2's free plan allows 2,500 of those a day and then refuses with 403 Forbidden.
    STORAGES["backups"] = _bucket("BACKUP_STORAGE", overwrite=True)

# HSTS preload is a long-term commitment to the browsers' HTTPS list; decide after go-live (docs/DEPLOY.md).
SILENCED_SYSTEM_CHECKS = ["security.W021"]
SESSION_COOKIE_NAME = "ddc_session"
CSRF_COOKIE_NAME = "ddc_csrf"
