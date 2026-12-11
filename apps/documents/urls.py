from django.urls import path

from . import views, views_paper

app_name = "documents"

urlpatterns = [
    path("paper-files/", views_paper.paper_files_page, name="paper_files"),
    path("paper-files/upload/", views_paper.paper_files_upload, name="paper_files_upload"),
    path("paper-files/batch/", views_paper.paper_files_batch, name="paper_files_batch"),
    path("paper-files/reader-key/", views_paper.paper_reader_key, name="paper_reader_key"),
    path("paper-files/reader/status/", views_paper.reader_status, name="reader_status"),
    path("paper-files/reader/batch/", views_paper.reader_batch, name="reader_batch"),
    path("paper-files/reader/results/", views_paper.reader_results, name="reader_results"),
    path("paper-files/approve-all/", views_paper.paper_files_approve_all, name="paper_files_approve_all"),
    path("paper-files/results/", views_paper.paper_files_results, name="paper_files_results"),
    path("paper-files/<int:pk>/", views_paper.paper_file_review, name="paper_file_review"),
    path("paper-files/photo/<int:pk>/", views_paper.paper_file_photo, name="paper_file_photo"),
    path("upload/<int:person_pk>/", views.upload, name="upload"),
    path("link/<int:person_pk>/", views.add_link, name="add_link"),
    path("compare/<int:person_pk>/", views.comparison, name="compare"),
    path("consent/<int:person_pk>/<int:pk>.pdf", views.consent_pdf, name="consent_pdf"),
    path("compare/<int:person_pk>/image.jpg", views.comparison_image, name="compare_image"),
    path("<int:pk>/", views.detail, name="detail"),
    path("<int:pk>/archive/", views.archive, name="archive"),
    path("<int:pk>/file/", views.original, name="original"),
    path("<int:pk>/preview/", views.preview, name="preview"),
]
