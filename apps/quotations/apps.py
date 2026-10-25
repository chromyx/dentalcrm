from django.apps import AppConfig


class QuotationsConfig(AppConfig):
    name = "apps.quotations"
    label = "quotations"

    def ready(self):
        from apps.audit import recorder

        from .models import Quotation, QuotationExtra, QuotationLine, QuotationOption, QuotationText, QuotationVersion

        for model in (Quotation, QuotationVersion, QuotationOption, QuotationLine, QuotationExtra, QuotationText):
            recorder.register(model)
