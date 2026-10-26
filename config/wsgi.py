import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.prod")

application = get_wsgi_application()


def _warm_up():
    """Compile the pages' templates once at start (gunicorn --preload shares them with every worker), so the first
    person to open a page after a deploy doesn't wait for it. Never stops the start if something is missing."""
    from django.conf import settings
    from django.template import TemplateDoesNotExist
    from django.template.loader import get_template

    if settings.DEBUG:
        return
    for name in ("base.html", "people/today.html", "people/lead_board.html", "people/lead_list.html",
                 "people/patient_list.html", "people/person_detail.html", "quotations/version.html",
                 "quotations/list.html", "finance/overview.html", "visits/visit_form.html", "visits/calendar.html",
                 "accounts/login.html", "quotations/pdf.html"):
        try:
            get_template(name)
        except TemplateDoesNotExist:
            pass


_warm_up()
