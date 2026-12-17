"""Password recovery (owner, 2026-12-17): "Forgot password?" by e-mail and confirming each user's e-mail.

A new-password link goes only to an address its owner confirmed with a link. While a live copy has no EMAIL_URL
nothing is sent and the pages say to ask the Owner (Settings → Users → Set a new password).
"""

import hashlib
import logging
from contextlib import contextmanager

from axes.helpers import get_client_ip_address
from axes.utils import reset as unlock
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_not_required
from django.contrib.auth.forms import PasswordResetForm
from django.core import signing
from django.core.cache import cache
from django.core.mail import send_mail
from django.shortcuts import redirect, render
from django.template.loader import render_to_string
from django.urls import reverse, reverse_lazy
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from apps.audit import recorder

from .tasks import send_reset_mail

log = logging.getLogger(__name__)
CONFIRM_SALT = "accounts.confirm-email"
CONFIRM_DAYS = 3
LIMITS = {"ip": 10, "email": 3}  # new-password requests per hour, from one device and for one address


def email_ready():
    """False on a live copy whose EMAIL_URL is still the default: the mails would only reach the server log."""
    return settings.DEBUG or not settings.EMAIL_BACKEND.endswith("console.EmailBackend")


@contextmanager
def acting_as(user):
    """The history names the person who used their own link, not "system"."""
    token = recorder.set_current_user(user)
    try:
        yield
    finally:
        recorder.reset_current_user(token)


def password_set(user, how):
    """After any new password: the history says how (never the password) and wrong-password locks are lifted."""
    recorder.record("update", user, {"password": [None, how]})
    unlock(username=user.get_username())


def _fingerprint(email):
    return hashlib.sha256(email.lower().encode()).hexdigest()[:16]  # the link carries no readable address


def send_confirmation(request, user):
    """E-mail the person a link that confirms their address, and say on the page whether it went."""
    from apps.core.models import ClinicSettings

    if not email_ready():
        messages.error(request, _("E-mail sending is not set up yet, so no link can be sent."))
        return
    token = signing.dumps([user.pk, _fingerprint(user.email)], salt=CONFIRM_SALT)
    link = request.build_absolute_uri(reverse("accounts:email_confirm", args=[token]))
    try:
        send_mail(_("Kartela: confirm your e-mail"),
                  _("Open this link to confirm that this e-mail belongs to %(username)s at %(clinic)s. "
                    "It works for %(days)s days.\n\n%(link)s\n\nAfter that, “Forgot password?” on the login page "
                    "can send a new-password link to this address.")
                  % {"username": user.get_username(), "clinic": ClinicSettings.get().name, "days": CONFIRM_DAYS,
                     "link": link}, None, [user.email])
    except Exception:
        log.exception("The e-mail confirmation link could not be sent")
        messages.error(request, _("The e-mail could not be sent. Check the e-mail settings and try again."))
        return
    if settings.EMAIL_BACKEND.endswith("console.EmailBackend"):  # a test copy: "sent" would not be true
        messages.warning(request, _("Test copy: no e-mail leaves this computer. Open the link here to confirm: %(link)s")
                         % {"link": link})
        return
    messages.success(request, _("A confirmation link was sent to %(email)s. It works for %(days)s days.")
                     % {"email": user.email, "days": CONFIRM_DAYS})


@login_not_required
def email_confirm(request, token):
    try:
        pk, fingerprint = signing.loads(token, salt=CONFIRM_SALT, max_age=CONFIRM_DAYS * 24 * 3600)
    except signing.BadSignature:  # also an expired link
        pk = fingerprint = None
    user = get_user_model().objects.filter(pk=pk, is_active=True).first() if pk else None
    ok = user is not None and bool(user.email) and _fingerprint(user.email) == fingerprint
    if ok and not user.email_verified:
        user.email_confirmed = user.email
        with acting_as(user):
            user.save(update_fields=["email_confirmed"])
    return render(request, "accounts/auth_message.html", {
        "heading": _("E-mail confirmed") if ok else _("This link does not work"),
        "text": _("From now on “Forgot password?” on the login page can send a new-password link to this address.")
        if ok else _("It is older than %(days)s days or the e-mail was changed since. Ask for a new one: "
                     "Change password, or the Owner in Settings → Users.") % {"days": CONFIRM_DAYS}})


@require_POST
def email_verify(request):
    """A logged-in person sends the confirmation link to their own address (Change password page)."""
    if request.user.email:
        send_confirmation(request, request.user)
    return redirect("accounts:password_change")


def _under_limit(kind, value):
    key = f"password-reset:{kind}:{value}"
    cache.add(key, 0, timeout=3600)
    return cache.incr(key) <= LIMITS[kind]


class ResetForm(PasswordResetForm):
    def get_users(self, email):
        return (user for user in super().get_users(email) if user.email_verified)

    def send_mail(self, subject_template_name, email_template_name, context, from_email, to_email,
                  html_email_template_name=None):
        subject = "".join(render_to_string(subject_template_name, context).splitlines())
        send_reset_mail.delay(subject, render_to_string(email_template_name, context), to_email)


class ResetView(auth_views.PasswordResetView):
    form_class = ResetForm
    template_name = "accounts/password_reset.html"
    subject_template_name = "accounts/password_reset_subject.txt"
    email_template_name = "accounts/password_reset_email.txt"
    success_url = reverse_lazy("accounts:password_reset_done")

    def get_context_data(self, **kwargs):
        return {**super().get_context_data(**kwargs), "email_ready": email_ready()}

    def form_valid(self, form):
        from apps.core.models import ClinicSettings

        if not email_ready():
            return redirect("accounts:password_reset")
        address = form.cleaned_data["email"]
        if not (_under_limit("ip", get_client_ip_address(self.request)) and _under_limit("email", _fingerprint(address))):
            log.warning("Too many password reset requests; nothing sent")
            return redirect(self.success_url)  # the same answer as always
        self.extra_email_context = {"clinic": ClinicSettings.get().name}
        return super().form_valid(form)


class ResetConfirmView(auth_views.PasswordResetConfirmView):
    template_name = "accounts/password_reset_confirm.html"
    success_url = reverse_lazy("accounts:password_reset_complete")

    def form_valid(self, form):
        response = super().form_valid(form)
        with acting_as(form.user):
            password_set(form.user, "new password from an e-mail link")
        return response
