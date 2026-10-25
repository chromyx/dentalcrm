from django.urls import path

from . import views

app_name = "core"

urlpatterns = [
    path("", views.home, name="home"),
    path("health/", views.health, name="health"),
    path("system-check/", views.system_check_page, name="system_check"),
    path("system-check/test.pdf", views.test_pdf, name="test_pdf"),
]
