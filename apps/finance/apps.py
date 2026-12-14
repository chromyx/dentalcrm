from django.apps import AppConfig


class FinanceConfig(AppConfig):
    name = "apps.finance"
    label = "finance"

    def ready(self):
        from apps.audit import recorder

        from .models import (BillIntake, ClinicCost, CreditUse, DayClose, DoctorAgreement, DoctorPaymentReport,
                             DoctorPayout, Expense, Payment, SupplierInvoice)

        recorder.register(BillIntake)
        recorder.register(ClinicCost)
        recorder.register(CreditUse)
        recorder.register(DayClose)
        recorder.register(DoctorAgreement)
        recorder.register(DoctorPayout)
        recorder.register(DoctorPaymentReport)
        recorder.register(Expense)
        recorder.register(Payment)
        recorder.register(SupplierInvoice)
