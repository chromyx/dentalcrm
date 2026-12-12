from concurrent.futures import ThreadPoolExecutor
from threading import Event
from unittest.mock import patch

import pytest
from django.db import connections

from apps.core.models import ClinicPackage
from apps.core import plans


@pytest.mark.django_db(transaction=True)
def test_late_first_delivery():
    assert not ClinicPackage.objects.exists()
    waiting, delivered = Event(), Event()
    save = ClinicPackage.save

    def delayed(instance, *args, **kwargs):
        if instance.config_version == 3:
            waiting.set()
            assert delivered.wait(15)
        return save(instance, *args, **kwargs)

    def send(version):
        try:
            package = plans.parse({"plan": "pro", "config_version": str(version), "module_overrides": "{}"})
            return plans.receive(package)[0]
        except plans.Refused as e:
            return e.reason
        finally:
            connections.close_all()

    with patch.object(ClinicPackage, 'save', delayed), ThreadPoolExecutor(2) as pool:
        old = pool.submit(send, 3)
        assert waiting.wait(15)
        try:
            assert pool.submit(send, 4).result(timeout=15) == 'stored'
        finally:
            delivered.set()
        assert (old.result(), plans.held()["config_version"]) == ("older", 4)
