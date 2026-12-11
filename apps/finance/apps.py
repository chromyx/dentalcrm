from django.apps import AppConfig


class FinanceConfig(AppConfig):
    name = "apps.finance"
    label = "finance"

    def ready(self):
        from apps.audit import recorder

        from .models import ClinicCost, Expense, Payment

        recorder.register(ClinicCost)
        recorder.register(Expense)
        recorder.register(Payment)
