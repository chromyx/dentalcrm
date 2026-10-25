from django.urls import path

from . import views

app_name = "people"

urlpatterns = [
    path("patients/", views.patient_list, name="patient_list"),
    path("patients/new/", views.patient_create, name="patient_create"),
    path("leads/", views.lead_list, name="lead_list"),
    path("leads/new/", views.lead_create, name="lead_create"),
    path("leads/<int:pk>/convert/", views.lead_convert, name="lead_convert"),
    path("people/<int:pk>/", views.person_detail, name="detail"),
    path("people/<int:pk>/edit/", views.person_edit, name="edit"),
    path("people/<int:pk>/tags/", views.person_tags, name="tags"),
    path("people/<int:pk>/archive/", views.person_archive, name="archive"),
    path("people/<int:pk>/photo/", views.person_photo, name="photo"),
]
