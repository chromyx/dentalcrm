from django.urls import path

from . import views

app_name = "backups"

urlpatterns = [
    path("", views.backups_page, name="page"),
    path("now/", views.backup_now, name="now"),
    path("restore-test/", views.restore_test_now, name="restore_test"),
]
