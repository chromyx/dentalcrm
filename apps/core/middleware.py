"""Extra browser security headers (spec §21)."""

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
