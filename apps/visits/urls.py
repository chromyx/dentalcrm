from django.urls import path

from . import views

app_name = "visits"

urlpatterns = [
    path("new/<int:person_pk>/", views.create, name="create"),
    path("<int:pk>/", views.edit, name="edit"),
    path("<int:pk>/done/", views.done, name="done"),
    path("<int:pk>/archive/", views.archive, name="archive"),
    path("<int:pk>/pdf/", views.visit_pdf, name="pdf"),
    path("from-preventiv/<int:version_pk>/", views.plan, name="plan"),
    path("plan-line/<int:line_pk>/", views.plan_line, name="plan_line"),
    path("treatment-plan/new/<int:person_pk>/", views.treatment_plan_new, name="treatment_plan_new"),  # K1a, core
    path("treatment-plan/<int:pk>/", views.treatment_plan, name="treatment_plan"),
    path("appointments/<int:pk>/move/", views.appointment_move, name="appointment_move"),
    path("<int:visit_pk>/appointments/new/", views.appointment_edit, name="appointment_new"),
    path("appointments/<int:pk>/", views.appointment_edit, name="appointment_edit"),
    path("appointments/book/", views.book, name="book"),
    path("appointments/<int:pk>/status/", views.appointment_status, name="appointment_status"),
    path("calendar/", views.calendar, name="calendar"),
]
