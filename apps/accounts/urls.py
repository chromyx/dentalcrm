from django.contrib.auth import views as auth_views
from django.urls import path, reverse, reverse_lazy
from django.views.decorators.cache import never_cache

from . import views_users

app_name = "accounts"


class LoginView(auth_views.LoginView):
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
]
