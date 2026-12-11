from django.apps import AppConfig


class FinanceConfig(AppConfig):
    name = "apps.finance"
    label = "finance"

    def ready(self):
        from apps.audit import recorder

        from .models import ClinicCost, DoctorPayout, Expense, Payment

        recorder.register(ClinicCost)
        recorder.register(DoctorPayout)
        recorder.register(Expense)
        recorder.register(Payment)
