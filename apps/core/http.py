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


def open_stored(field):
    """Open an uploaded file for sending, or "not found" when it is missing from the storage (never a crash page)."""
    from django.http import Http404

    if not field:
        raise Http404
    try:
        if not field.storage.exists(field.name):
            raise Http404
        return field.open("rb")
    except Http404:
        raise
    except Exception as exc:  # storage unreachable or refusing: report it, show "not found"
        import logging

        logging.getLogger(__name__).warning("Stored file %s could not be opened: %s", field.name, exc)
        raise Http404 from exc
