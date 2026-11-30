from django.urls import path

from . import views, views_paper

app_name = "documents"

urlpatterns = [
    path("paper-files/", views_paper.paper_files_page, name="paper_files"),
    path("paper-files/upload/", views_paper.paper_files_upload, name="paper_files_upload"),
    path("paper-files/batch/", views_paper.paper_files_batch, name="paper_files_batch"),
    path("paper-files/results/", views_paper.paper_files_results, name="paper_files_results"),
    path("paper-files/<int:pk>/", views_paper.paper_file_review, name="paper_file_review"),
    path("paper-files/photo/<int:pk>/", views_paper.paper_file_photo, name="paper_file_photo"),
    path("upload/<int:person_pk>/", views.upload, name="upload"),
    path("link/<int:person_pk>/", views.add_link, name="add_link"),
    path("compare/<int:person_pk>/", views.comparison, name="compare"),
    path("compare/<int:person_pk>/image.jpg", views.comparison_image, name="compare_image"),
    path("<int:pk>/", views.detail, name="detail"),
    path("<int:pk>/archive/", views.archive, name="archive"),
    path("<int:pk>/file/", views.original, name="original"),
    path("<int:pk>/preview/", views.preview, name="preview"),
]
