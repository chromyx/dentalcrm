from django.contrib import admin
from django.contrib.auth.decorators import login_not_required
from django.urls import include, path
from django.views.i18n import set_language

urlpatterns = [
    path("admin/", admin.site.urls),
    path("accounts/", include("apps.accounts.urls")),
    path("settings/history/", include("apps.audit.urls")),
    path("settings/backups/", include("apps.backups.urls")),
    # Language switcher (POST only). Public so the login page can switch language too.
    path("i18n/setlang/", login_not_required(set_language), name="set_language"),
    path("price-list/", include("apps.catalogue.urls")),
    path("preventivs/", include("apps.quotations.urls")),
    path("", include("apps.people.urls")),
    path("", include("apps.core.urls")),
]
