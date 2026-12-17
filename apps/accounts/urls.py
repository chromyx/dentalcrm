from django.contrib.auth import views as auth_views
from django.urls import path, reverse, reverse_lazy
from django.utils.translation import gettext_lazy
from django.views.decorators.cache import never_cache

from . import recovery, views_users

app_name = "accounts"


class LoginView(auth_views.LoginView):
    def form_valid(self, form):
        from django.conf import settings
        from django.shortcuts import redirect

        user = form.get_user()
        first = user.is_superuser and not user.last_login and settings.OTHER_CLINIC and not settings.KARTELA_OPERATOR_ID
        response = super().form_valid(form)
        if first:
            return redirect("core:settings")
        return response

    def get_default_redirect_url(self):
        """Staff start on Klinika (owner's decision 2026-12-09); Owner and Admin on Today."""
        return super().get_default_redirect_url() if self.request.user.is_staff else reverse("clinic:home")

urlpatterns = [
    path("users/", views_users.users, name="users"),
    path("users/new/", views_users.user_edit, name="user_new"),
    path("users/<int:pk>/", views_users.user_edit, name="user_edit"),
    path(
        "login/",
        never_cache(LoginView.as_view(template_name="accounts/login.html", redirect_authenticated_user=True)),
        name="login",
    ),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path(
        "password/",
        auth_views.PasswordChangeView.as_view(
            template_name="accounts/password_change.html",
            success_url=reverse_lazy("accounts:password_change_done"),
        ),
        name="password_change",
    ),
    path(
        "password/done/",
        auth_views.PasswordChangeDoneView.as_view(template_name="accounts/password_change_done.html"),
        name="password_change_done",
    ),
    path("password/forgot/", recovery.ResetView.as_view(), name="password_reset"),
    path("password/forgot/sent/", auth_views.PasswordResetDoneView.as_view(
        template_name="accounts/auth_message.html",
        extra_context={"heading": gettext_lazy("Check your e-mail"),
                       "text": gettext_lazy("If this e-mail belongs to an account and is confirmed, a link to set a new "
                                            "password is on its way. It works for 1 hour. Nothing arrived? Look in the "
                                            "spam folder, or ask the clinic's Owner.")}), name="password_reset_done"),
    path("password/reset/<uidb64>/<token>/", recovery.ResetConfirmView.as_view(), name="password_reset_confirm"),
    path("password/changed/", auth_views.PasswordResetCompleteView.as_view(
        template_name="accounts/auth_message.html",
        extra_context={"heading": gettext_lazy("Password changed"),
                       "text": gettext_lazy("Log in with your new password.")}), name="password_reset_complete"),
    path("email/confirm/", recovery.email_verify, name="email_verify"),
    path("email/confirm/<str:token>/", recovery.email_confirm, name="email_confirm"),
]
