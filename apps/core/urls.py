from django.urls import path

from . import views, views_pilot, views_settings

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
    path("system-check/test.pdf", views.test_pdf, name="test_pdf"),
    path("note-to-kartela/", views_pilot.feedback, name="feedback"),
    path("settings/notes/", views_pilot.feedback_list, name="feedback_list"),
    path("settings/notes/<int:pk>/done/", views_pilot.feedback_done, name="feedback_done"),
    path("settings/usage/", views_pilot.usage, name="usage"),
    path("whats-new/", views_pilot.whats_new, name="whats_new"),
]
