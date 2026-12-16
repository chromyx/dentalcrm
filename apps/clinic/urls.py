from django.urls import path

from . import hours, quote_queue, reception, replies, to_check, views, waitlist

app_name = "clinic"

urlpatterns = [
    path("klinika/quotes/", quote_queue.inbox, name="quote_queue"),
    path("klinika/quotes/<int:pk>/", quote_queue.action, name="quote_action"),
    path("klinika/waiting/", waitlist.index, name="waitlist"),
    path("klinika/waiting/<int:pk>/", waitlist.decide, name="wait_decide"),
    path("klinika/reception/", reception.queue, name="reception"),
    path("klinika/reception/<int:pk>/", reception.update, name="reception_update"),
    path("webhooks/whatsapp/", replies.webhook, name="whatsapp_webhook"),
    path("klinika/", views.home, name="home"),
    path("klinika/new/", views.register, name="register"),
    path("klinika/prices/", views.prices, name="prices"),
    path("klinika/new/<int:person_pk>/", views.visit_new, name="register_for"),
    path("klinika/visit/<int:pk>/price/", views.price, name="price"),
    path("klinika/patient/<int:person_pk>/pay/", views.pay_debts, name="pay_debts"),
    path("klinika/receipt/<int:pk>/", views.receipt, name="receipt"),
    path("klinika/receipt/<int:pk>/80mm/", views.receipt_80mm, name="receipt_80mm"),
    path("klinika/receipt/<int:pk>/a4.pdf", views.invoice_pdf, name="invoice_pdf"),
    path("settings/doctors/", views.doctors, name="doctors"),
    path("settings/chairs/", views.chairs, name="chairs"),  # K1b
    path("settings/hours/", hours.hours_page, name="hours"),  # ID6
    path("calendar/absences/", hours.absences_page, name="absences"),
    path("calendar/absences/<int:pk>/remove/", hours.absence_remove, name="absence_remove"),
    path("klinika/doctor-requests/", hours.requests_page, name="doctor_requests"),
    path("klinika/doctor-requests/<int:pk>/", hours.request_action, name="doctor_request_action"),
    path("settings/whatsapp/", views.whatsapp_settings, name="whatsapp"),
    path("settings/messages/", views.messaging_settings, name="messaging"),  # N1
    path("klinika/messages/replies/", views.reply_list, name="replies"),
    path("klinika/messages/replies/<int:pk>/review/", views.review_reply, name="review_reply"),
    path("klinika/messages/", views.messages_page, name="messages"),  # N1
    path("klinika/messages/<int:pk>/", views.message_action, name="message_action"),
    path("settings/lab/", views.lab_settings, name="lab"),
    path("klinika/scans/", views.scans_page, name="scans"),  # L2
    path("klinika/scans/<int:pk>/file/<int:n>/", to_check.scan_file, name="scan_file"),
    path("klinika/to-check/", to_check.page, name="to_check"),  # ID7
    path("klinika/to-check/<int:pk>/close/", to_check.close_trouble, name="trouble_close"),
    path("klinika/scans/<int:pk>/open/", views.scan_open, name="scan_open"),
    path("klinika/visit/<int:visit_pk>/scan-order/", views.scan_order_new, name="scan_order_new"),
    path("r/<str:token>/", views.public_receipt, name="public_receipt"),  # what the QR opens: short, so the QR stays small
]
