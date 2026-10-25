from django.urls import path

from . import views

app_name = "finance"

urlpatterns = [
    path("", views.overview, name="overview"),
    path("expenses/new/<int:person_pk>/", views.create, name="expense_create"),
    path("expenses/<int:pk>/", views.edit, name="expense_edit"),
    path("expenses/<int:pk>/archive/", views.archive, name="expense_archive"),
    path("expenses/<int:pk>/receipt/", views.receipt, name="expense_receipt"),
]
