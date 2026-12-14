from django.urls import path

from . import views

app_name = "clinic"

urlpatterns = [
    path("klinika/", views.home, name="home"),
    path("klinika/new/", views.register, name="register"),
    path("klinika/prices/", views.prices, name="prices"),
    path("klinika/new/<int:person_pk>/", views.visit_new, name="register_for"),
    path("klinika/visit/<int:pk>/price/", views.price, name="price"),
    path("klinika/patient/<int:person_pk>/pay/", views.pay_debts, name="pay_debts"),
    path("klinika/lab/<int:pk>/", views.lab_file, name="lab_file"),
    path("klinika/receipt/<int:pk>/", views.receipt, name="receipt"),
    path("klinika/receipt/<int:pk>/80mm/", views.receipt_80mm, name="receipt_80mm"),
    path("klinika/receipt/<int:pk>/a4.pdf", views.invoice_pdf, name="invoice_pdf"),
    path("settings/doctors/", views.doctors, name="doctors"),
    path("settings/whatsapp/", views.whatsapp_settings, name="whatsapp"),
    path("settings/lab/", views.lab_settings, name="lab"),
    path("r/<str:token>/", views.public_receipt, name="public_receipt"),  # what the QR opens: short, so the QR stays small
]
