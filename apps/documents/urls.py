from django.urls import path

from . import views

app_name = "documents"

urlpatterns = [
    path("upload/<int:person_pk>/", views.upload, name="upload"),
    path("link/<int:person_pk>/", views.add_link, name="add_link"),
    path("compare/<int:person_pk>/", views.comparison, name="compare"),
    path("compare/<int:person_pk>/image.jpg", views.comparison_image, name="compare_image"),
    path("<int:pk>/", views.detail, name="detail"),
    path("<int:pk>/archive/", views.archive, name="archive"),
    path("<int:pk>/file/", views.original, name="original"),
    path("<int:pk>/preview/", views.preview, name="preview"),
]
