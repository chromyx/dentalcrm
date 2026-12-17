from django.urls import path

from . import views, views_contact, views_work

app_name = "people"

urlpatterns = [
    path("patients/", views.patient_list, name="patient_list"),
    path("patients/new/", views.patient_create, name="patient_create"),
    path("patients/import/", views.patient_import, name="patient_import"),
    path("patients/import/template.xlsx", views.patient_import_template, name="patient_import_template"),
    path("people/<int:pk>/merge/", views.person_merge, name="merge"),
    path("patients/duplicates/", views.duplicates, name="duplicates"),  # K1b
    path("patients/archived/", views.archived_people, name="archived"),
    path("leads/", views.lead_list, name="lead_list"),
    path("leads/board/", views_work.lead_board, name="lead_board"),
    path("leads/excel/", views.lead_excel, name="lead_excel"),
    path("coming-up/", views_work.coming_up, name="coming_up"),
    path("search/", views_work.search, name="search"),
    path("leads/new/", views.lead_create, name="lead_create"),
    path("leads/<int:pk>/convert/", views.lead_convert, name="lead_convert"),
    path("people/<int:pk>/", views.person_detail, name="detail"),
    path("people/<int:pk>/edit/", views.person_edit, name="edit"),
    path("people/<int:pk>/tags/", views.person_tags, name="tags"),
    path("people/<int:pk>/archive/", views.person_archive, name="archive"),
    path("people/<int:pk>/remove-as-patient/", views.remove_as_patient, name="remove_as_patient"),
    path("people/<int:pk>/photo/", views.person_photo, name="photo"),
    path("people/<int:pk>/notes/", views.note_add, name="note_add"),
    path("notes/<int:pk>/edit/", views.note_edit, name="note_edit"),
    path("notes/<int:pk>/pin/", views.note_pin, name="note_pin"),
    path("notes/<int:pk>/archive/", views.note_archive, name="note_archive"),
    path("people/<int:pk>/contact/", views_contact.log_contact, name="log_contact"),
    path("contacts/<int:pk>/", views_contact.contact_edit, name="contact_edit"),
    path("people/<int:pk>/follow-up/", views_contact.follow_up_add, name="follow_up_add"),
    path("follow-ups/<int:pk>/", views_contact.follow_up_edit, name="follow_up_edit"),
    path("leads/<int:pk>/stage/", views_contact.lead_stage, name="lead_stage"),
    path("people/<int:pk>/journey/", views_contact.journey_stage, name="journey_stage"),
]
