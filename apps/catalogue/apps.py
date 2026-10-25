from django.apps import AppConfig


class CatalogueConfig(AppConfig):
    name = "apps.catalogue"
    label = "catalogue"

    def ready(self):
        from apps.audit import recorder

        from .models import Package, PackageLine, Service, ServiceCategory, TextBlock

        for model in (ServiceCategory, Service, Package, PackageLine, TextBlock):
            recorder.register(model)
