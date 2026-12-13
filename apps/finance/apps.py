from django.apps import AppConfig


class FinanceConfig(AppConfig):
    name = "apps.finance"
    label = "finance"

    def ready(self):
        from apps.audit import recorder

        from .models import ClinicCost, CreditUse, DayClose, DoctorPayout, Expense, Payment, SupplierInvoice

        recorder.register(ClinicCost)
        recorder.register(CreditUse)
        recorder.register(DayClose)
        recorder.register(DoctorPayout)
        recorder.register(Expense)
        recorder.register(Payment)
        recorder.register(SupplierInvoice)
