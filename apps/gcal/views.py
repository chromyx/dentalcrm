import secrets as pysecrets

from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_not_required
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from apps.backups.views import staff_member_required

from . import google, services
from .models import GoogleConnection


class ClientForm(forms.Form):
    client_id = forms.CharField(label=gettext_lazy("OAuth client ID"), max_length=200)
    client_secret = forms.CharField(label=gettext_lazy("OAuth client secret"), required=False,
                                    widget=forms.PasswordInput(render_value=False),
                                    help_text=gettext_lazy("Stored encrypted and never shown again. Leave empty to keep the saved one."))


def _redirect_uri(request):
    return request.build_absolute_uri(reverse("gcal:callback"))


@staff_member_required
def google_page(request):
    conn = GoogleConnection.get()
    form = ClientForm(request.POST or None, initial={"client_id": conn.client_id})
    if request.method == "POST":
        action = request.POST.get("action")
        if action == "client" and form.is_valid():
            services.save_client(form.cleaned_data["client_id"], form.cleaned_data["client_secret"])
            messages.success(request, _("Saved. Now press Connect and log in with the clinic's Google account."))
            return redirect("gcal:page")
        if action == "connect" and conn.client_id and conn.client_secret:
            state = pysecrets.token_urlsafe(24)
            request.session["gcal_state"] = state
            return redirect(google.auth_url(conn.client_id, _redirect_uri(request), state))
        if action == "settings":
            if request.POST.get("names") in GoogleConnection.Names.values:
                conn.names = request.POST["names"]
            conn.active = bool(request.POST.get("active"))
            conn.save()
            messages.success(request, _("Saved."))
            return redirect("gcal:page")
        if action == "sync":
            try:
                changes = services.sync()
            except google.GoogleError as exc:
                messages.error(request, _("Google refused: %(error)s") % {"error": exc})
            else:
                messages.success(request, _("Google Calendar is up to date (%(n)s changes).") % {"n": changes or 0})
            return redirect("gcal:page")
        if action == "feed":  # make (or renew) the calendar feed link; the old link stops working at once
            from .feed import new_token

            new_token()
            messages.success(request, _("New calendar link made. Add it to the calendar apps again; the old link no longer works."))
            return redirect(f"{reverse('gcal:page')}#feed")
        if action == "disconnect":
            services.disconnect()
            messages.success(request, _("Disconnected. The events already in Google stay there."))
            return redirect("gcal:page")
    feed_url = request.build_absolute_uri(reverse("gcal:feed", args=[conn.feed_token])) if conn.feed_token else ""
    return render(request, "gcal/google.html", {"conn": conn, "form": form, "redirect_uri": _redirect_uri(request), "feed_url": feed_url,
                                                "nav_active": "settings"})


@login_not_required
def feed(request, token):
    """The calendar feed. Public by design (calendar apps can't log in): the long secret link is the key."""
    import hmac

    from django.http import Http404, HttpResponse

    from apps.core.models import ClinicSettings

    from .feed import ics

    stored = GoogleConnection.get().feed_token
    if not stored or not hmac.compare_digest(stored, token):
        raise Http404
    response = HttpResponse(ics(ClinicSettings.get().name), content_type="text/calendar; charset=utf-8")
    response["Cache-Control"] = "private, max-age=300"
    return response


@staff_member_required
def callback(request):
    """Google sends the clinic back here after the login."""
    state = request.session.pop("gcal_state", None)
    if not state or request.GET.get("state") != state:
        messages.error(request, _("The Google login could not be confirmed. Please press Connect again."))
        return redirect("gcal:page")
    if request.GET.get("error"):
        messages.error(request, _("Google login was cancelled."))
        return redirect("gcal:page")
    try:
        services.finish_connect(request.GET.get("code", ""), _redirect_uri(request))
        changes = services.sync()
    except google.GoogleError as exc:
        messages.error(request, _("Google refused: %(error)s") % {"error": exc})
    else:
        messages.success(request, _("Connected to Google Calendar (%(n)s events added).") % {"n": changes or 0})
    return redirect("gcal:page")
