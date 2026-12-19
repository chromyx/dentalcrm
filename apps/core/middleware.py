"""Extra browser security headers (spec §21), and the visitor's real address behind the proxy."""

import ipaddress


def client_ip(request):
    """The visitor's address for the login lock and the reset limit (AXES_CLIENT_IP_CALLABLE). On the server every
    request reaches Django from the proxy's private address, so all devices looked like one (2026-12-19). Only when the
    request comes from a private address (the proxy) is X-Forwarded-For used, and only its last entry: the one the proxy
    added itself; anything a visitor typed into the header sits before it."""
    remote = request.META.get("REMOTE_ADDR", "")
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "").split(",")[-1].strip()
    try:
        if forwarded and ipaddress.ip_address(remote).is_private:
            return str(ipaddress.ip_address(forwarded))
    except ValueError:
        pass
    return remote or None

CSP = "; ".join([
    "default-src 'self'",
    "script-src 'self' 'unsafe-inline'",   # small inline scripts in templates; no third-party scripts at all
    "style-src 'self' 'unsafe-inline'",
    "img-src 'self' data: blob:",
    "connect-src 'self'",
    "font-src 'self'",
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "frame-ancestors {frames}",            # the CRM can never be shown inside another site
])
PERMISSIONS = "camera=(self), microphone=(), geolocation=(), payment=(), usb=(), interest-cohort=()"


class SecurityHeadersMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        from django.conf import settings

        response.setdefault("Content-Security-Policy", CSP.format(frames=getattr(settings, "CSP_FRAME_ANCESTORS", "'none'")))
        response.setdefault("Permissions-Policy", PERMISSIONS)
        response.setdefault("X-Content-Type-Options", "nosniff")
        response.setdefault("Referrer-Policy", "same-origin")
        if request.user.is_authenticated if hasattr(request, "user") else False:
            response.setdefault("Cache-Control", "private, no-store")  # patient pages never cached by shared devices/proxies
        return response


def demo_language(get_response):
    """3.4: the demo site opens in Albanian whatever the browser's language, until the visitor picks another one."""
    from django.conf import settings

    def middleware(request):
        request.COOKIES.setdefault(settings.LANGUAGE_COOKIE_NAME, settings.LANGUAGE_CODE)
        return get_response(request)

    return middleware
