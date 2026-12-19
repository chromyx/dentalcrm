from django.urls import path

from . import views

app_name = "finance"

urlpatterns = [
    path("", views.overview, name="overview"),
    path("received/", views.received, name="received"),
    path("costs/", views.costs, name="costs"),
    path("doctors/", views.doctors, name="doctors"),
    path("doctors/agreements/", views.agreements, name="agreements"),  # F2b
    path("doctors/obligations/", views.obligations, name="obligations"),  # F3a, read only
    path("my/", views.my_money, name="mine"),
    path("my/payment/", views.my_payment, name="mine_payment"),  # F3b
    path("my/statement.pdf", views.my_statement, name="mine_pdf"),
    path("doctors/<int:pk>/statement.pdf", views.doctor_statement, name="doctor_pdf"),
    path("costs/new/", views.cost_edit, name="cost_create"),
    path("costs/lab-bill/", views.lab_bill, name="lab_bill"),
    path("costs/<int:pk>/bill/", views.cost_document, name="cost_document"),
    path("costs/lab-bills-received/", views.bills_received, name="bills_received"),  # L1 automatic lab bills
    path("costs/lab-bills-received/<int:pk>/bill/", views.bill_received_document, name="bill_received_document"),
    path("costs/<int:pk>/", views.cost_edit, name="cost_edit"),
    path("payments/new/<int:person_pk>/", views.payment_create, name="payment_create"),
    path("payments/<int:pk>/", views.payment_edit, name="payment_edit"),
    path("payments/<int:pk>/archive/", views.payment_archive, name="payment_archive"),
    path("payments/<int:pk>/correct/", views.payment_correct, name="payment_correct"),  # ID9 closed_day
    path("payments/<int:pk>/receipt/", views.payment_receipt, name="payment_receipt"),
    path("payments/<int:pk>/paid/", views.payment_mark_paid, name="payment_mark_paid"),
    path("month-close/", views.month_close, name="month_close"),
    path("day/", views.day_close, name="day_close"),  # F1a
    path("visits/<int:pk>/use-credit/", views.use_credit, name="use_credit"),  # F1a
    path("expenses/new/<int:person_pk>/", views.create, name="expense_create"),
    path("expenses/<int:pk>/", views.edit, name="expense_edit"),
    path("expenses/<int:pk>/archive/", views.archive, name="expense_archive"),
    path("expenses/<int:pk>/receipt/", views.receipt, name="expense_receipt"),
]
