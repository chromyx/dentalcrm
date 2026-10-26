"""Small helpers for views."""

from django.utils.http import url_has_allowed_host_and_scheme


def next_url(request, fallback):
    """Where to go after a form: the page it came from ("next"), but only inside the CRM; otherwise `fallback`."""
    target = request.POST.get("next") or request.GET.get("next") or ""
    if target and url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        return target
    return fallback
