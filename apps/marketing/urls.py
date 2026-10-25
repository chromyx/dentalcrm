from django.urls import path

from . import views

app_name = "marketing"

urlpatterns = [
    path("campaigns/", views.campaigns, name="campaigns"),
    path("campaigns/spend/new/", views.spend_edit, name="spend_new"),
    path("campaigns/spend/<int:pk>/", views.spend_edit, name="spend_edit"),
    path("campaigns/spend/<int:pk>/delete/", views.spend_delete, name="spend_delete"),
    path("settings/meta/", views.meta_page, name="meta"),
]
