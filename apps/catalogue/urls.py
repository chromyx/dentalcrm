from django.urls import path

from . import views

app_name = "catalogue"

urlpatterns = [
    path("", views.service_list, name="services"),
    path("starter/", views.starter_kit, name="starter"),
    path("services/<int:pk>/", views.service_edit, name="service_edit"),
    path("services/<int:pk>/archive/", views.service_archive, name="service_archive"),
    path("packages/", views.package_list, name="packages"),
    path("packages/new/", views.package_edit, name="package_new"),
    path("packages/<int:pk>/", views.package_edit, name="package_edit"),
    path("packages/<int:pk>/archive/", views.package_archive, name="package_archive"),
    path("texts/", views.text_list, name="texts"),
    path("texts/new/", views.text_edit, name="text_new"),
    path("texts/<int:pk>/", views.text_edit, name="text_edit"),
    path("texts/<int:pk>/archive/", views.text_archive, name="text_archive"),
]
