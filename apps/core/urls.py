from django.urls import path

from . import paddle_sandbox, views, views_control, views_pilot, views_settings

app_name = "core"

urlpatterns = [
    path("sandbox/paddle/events/", paddle_sandbox.webhook, name="sandbox_event"),
    path("sandbox/paddle/<int:pk>/checkout/", paddle_sandbox.checkout, name="sandbox_checkout"),
    path("", views.home, name="home"),
    path("settings/", views_settings.settings_page, name="settings"),
    path("settings/logo/", views_settings.clinic_logo, name="clinic_logo"),
    path("settings/warranty.pdf", views_settings.warranty_pdf, name="warranty_pdf"),
    path("app-icon/<int:size>.png", views_settings.app_icon, name="app_icon"),
    path("section/<slug:slug>/", views.section, name="section"),
    path("health/", views.health, name="health"),
    path("alive/", views.alive, name="alive"),
    path("settings/features/", views_settings.features, name="features"),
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
    # 5.2/5.3 Kartela's control page: the calls every copy answers with its key, and the page on the operator's copy
    path("kartela/status/", views_control.control_status, name="control_status"),
    path("kartela/paid-until/", views_control.control_paid_until, name="control_paid_until"),
    path("kartela/package/", views_control.control_package, name="control_package"),
    path("settings/clinics/", views_control.clinics, name="clinics"),
    path("settings/clinics/new/", views_control.clinic_new, name="clinic_new"),
    path("settings/clinics/<int:pk>/steps/", views_control.clinic_steps, name="clinic_steps"),
    path("settings/clinics/<int:pk>/provisioned/", views_control.clinic_provisioned, name="clinic_provisioned"),  # S1
    path("settings/clinics/<int:pk>/identity/", views_control.clinic_identity, name="clinic_identity"),  # S1
    path("settings/clinics/<int:pk>/paid-until/", views_control.clinic_paid_until, name="clinic_paid_until"),
    path("settings/clinics/<int:pk>/pilot/", views_control.clinic_pilot, name="clinic_pilot"),
    path("settings/clinics/<int:pk>/package/", views_control.clinic_package, name="clinic_package"),
    path("settings/clinics/<int:pk>/package/sync/", views_control.clinic_package_sync, name="clinic_package_sync"),
    path("settings/clinics/<int:pk>/archive/", views_control.clinic_archive, name="clinic_archive"),
]
