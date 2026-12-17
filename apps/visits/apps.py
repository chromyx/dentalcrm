from django.apps import AppConfig


class VisitsConfig(AppConfig):
    name = "apps.visits"
    label = "visits"

    def ready(self):
        from apps.audit import recorder

        from .models import Appointment, OrthoNote, PlanPhase, TreatmentPlan, Visit, VisitDoctorShare, VisitItem

        for model in (Visit, VisitItem, Appointment, VisitDoctorShare, TreatmentPlan, PlanPhase, OrthoNote):
            recorder.register(model)

        from . import signals  # noqa: F401
