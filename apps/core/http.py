"""Small helpers for views."""

from django.utils.http import url_has_allowed_host_and_scheme


def next_url(request, fallback):
    """Where to go after a form: the page it came from ("next"), but only inside the CRM; otherwise `fallback`."""
    target = request.POST.get("next") or request.GET.get("next") or ""
    if target and url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        return target
    return fallback


# Only these types are ever sent back for an uploaded file. Anything else (an old file saved as ".html", say)
# goes out as a plain download, so a file can never run as a page inside the CRM.
SAFE_TYPES = {"image/png", "image/jpeg", "image/webp", "image/heic", "image/heif", "application/pdf"}


def served_type(name):
    """The content type to send an uploaded file with: from its name, but only when it is a photo or a PDF."""
    import mimetypes

    guessed = mimetypes.guess_type(name or "")[0]
    return guessed if guessed in SAFE_TYPES else "application/octet-stream"
