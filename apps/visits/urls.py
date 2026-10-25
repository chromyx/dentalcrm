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
]
