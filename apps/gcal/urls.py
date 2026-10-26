from django.urls import path

from . import views

app_name = "gcal"

urlpatterns = [
    path("settings/google/", views.google_page, name="page"),
    path("settings/google/callback/", views.callback, name="callback"),
    path("calendar/feed/<str:token>.ics", views.feed, name="feed"),
]
