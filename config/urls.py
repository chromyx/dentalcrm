from django.conf import settings
from django.contrib import admin
from django.contrib.auth.decorators import login_not_required
from django.urls import include, path
from django.views.i18n import set_language

from apps.quotations.chart_link import patient_quotation
from apps.visits.report_link import patient_visit

urlpatterns = [
    path("kartela/v/<slug:token>/", patient_visit, name="patient_visit"),
    path("kartela/q/<slug:token>/", patient_quotation, name="patient_quotation"),
    path(settings.ADMIN_URL, admin.site.urls),
    path("accounts/", include("apps.accounts.urls")),
    path("settings/history/", include("apps.audit.urls")),
    path("settings/backups/", include("apps.backups.urls")),
    # Language switcher (POST only). Public so the login page can switch language too.
    path("i18n/setlang/", login_not_required(set_language), name="set_language"),
    path("price-list/", include("apps.catalogue.urls")),
    path("preventivs/", include("apps.quotations.urls")),
    path("visits/", include("apps.visits.urls")),
    path("money/", include("apps.finance.urls")),
    path("documents/", include("apps.documents.urls")),
    path("", include("apps.clinic.urls")),
    path("", include("apps.marketing.urls")),
    path("", include("apps.gcal.urls")),
    path("", include("apps.people.urls")),
    path("", include("apps.core.urls")),
]

handler400 = "apps.core.views.error_400"
handler403 = "apps.core.views.error_403"
handler404 = "apps.core.views.error_404"
handler500 = "apps.core.views.error_500"
