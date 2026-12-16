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


@pytest.mark.django_db(transaction=True)
def test_two_owners_choosing_features_from_the_same_page():
    """Only one choice is saved, also when no choice was ever made before; a package arriving then loses neither."""
    from threading import Barrier

    from django.core.exceptions import ValidationError

    from apps.core import modules
    from apps.core.models import ClinicModules

    for _round in range(5):
        ClinicModules.objects.all().delete()
        seen, start = modules.token(), Barrier(3)

        def choose(*on):
            try:
                start.wait(15)
                modules.save_choice(on, seen)
                return set(on)
            except ValidationError:
                return None
            finally:
                connections.close_all()

        def deliver(version):
            try:
                start.wait(15)
                return plans.receive(plans.parse({"plan": "pro", "config_version": str(version), "module_overrides": "{}"}))[0]
            finally:
                connections.close_all()

        with ThreadPoolExecutor(3) as pool:
            a, b = pool.submit(choose, "leads"), pool.submit(choose, "travel", "preventiva")
            package = pool.submit(deliver, _round + 1)
            saved = [r for r in (a.result(30), b.result(30)) if r is not None]
            assert package.result(30) == "stored"
        assert len(saved) <= 1
        assert modules.enabled() & set(modules.SWITCHES) == (saved[0] if saved else set(modules.SWITCHES))
