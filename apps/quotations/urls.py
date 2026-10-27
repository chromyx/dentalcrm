from django.urls import path

from . import views

app_name = "quotations"

urlpatterns = [
    path("", views.quotation_list, name="list"),
    path("new/<int:person_pk>/", views.create, name="create"),
    path("v/<int:pk>/", views.version_detail, name="version"),
    path("v/<int:pk>/pdf/", views.version_pdf, name="pdf"),
    path("v/<int:pk>/pdf/<str:name>", views.version_pdf, name="pdf_file"),  # same PDF; the name shows when shared
    path("<int:pk>/delete/", views.archive, name="archive"),
]
