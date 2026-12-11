from django.urls import path

from . import views, views_settings

app_name = "core"

urlpatterns = [
    path("", views.home, name="home"),
    path("settings/", views_settings.settings_page, name="settings"),
    path("settings/logo/", views_settings.clinic_logo, name="clinic_logo"),
    path("settings/warranty.pdf", views_settings.warranty_pdf, name="warranty_pdf"),
    path("app-icon/<int:size>.png", views_settings.app_icon, name="app_icon"),
    path("section/<slug:slug>/", views.section, name="section"),
    path("health/", views.health, name="health"),
    path("alive/", views.alive, name="alive"),
    path("settings/data/", views.data_page, name="data"),
    path("people/<int:pk>/export/", views.patient_export, name="patient_export"),
    path("manifest.webmanifest", views.manifest, name="manifest"),
    path("system-check/", views.system_check_page, name="system_check"),
    path("settings/ui-kit/", views.ui_kit, name="ui_kit"),
    path("system-check/test.pdf", views.test_pdf, name="test_pdf"),
]
