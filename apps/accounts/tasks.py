import logging

from celery import shared_task

log = logging.getLogger(__name__)


@shared_task(name="accounts.send_reset_mail")
def send_reset_mail(subject, body, to):
    """The "Forgot password?" e-mail, sent outside the request so the page answers just as fast for every address."""
    from django.core.mail import send_mail

    try:
        send_mail(subject, body, None, [to])
    except Exception:  # a mail server that refuses must not retry with the link: the person simply asks again
        log.exception("The password reset e-mail could not be sent")
