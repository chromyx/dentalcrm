from celery import shared_task

from apps.core.subscription import while_active


@shared_task(name="people.refresh_journeys")
@while_active
def refresh_journeys():
    """Every night: patients whose visit starts today move to Arrived (the date passing changes nothing on its own)."""
    from .models import PatientProfile
    from .services import refresh_journey

    count = 0
    for profile in PatientProfile.objects.select_related("person"):
        before = profile.journey_stage
        count += refresh_journey(profile.person) != before
    return count


@shared_task(name="people.refresh_auto_tags")
@while_active
def refresh_auto_tags():
    """Hourly: automatic tags that change with time alone (a visit that is over, a flight that has landed)."""
    from .auto_tags import refresh_all

    return refresh_all()
