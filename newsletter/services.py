import logging
import smtplib

from django.core.mail import EmailMultiAlternatives, get_connection
from django.core.signing import TimestampSigner
from django.template.loader import render_to_string
from django.urls import reverse

from core.emails import user_from_email
from newsletter.security import NewsletterEmailTemporarilyUnavailable

from .models import Subscriber

logger = logging.getLogger(__name__)


def build_unsubscribe_url(subscriber: Subscriber, request) -> str:
    signer = TimestampSigner()
    payload = {"email": subscriber.email}
    token = signer.sign_object(payload)
    return request.build_absolute_uri(reverse("newsletter:unsubscribe_confirm", args=[token]))


def build_double_opt_in_message(
    subscriber: Subscriber, *, confirmation_url: str, unsubscribe_url: str, connection=None
) -> EmailMultiAlternatives:
    """The message as it is sent. ``preview_emails`` shows it with made-up links."""
    context = {
        "subscriber": subscriber,
        "confirmation_url": confirmation_url,
        "unsubscribe_url": unsubscribe_url,
    }

    subject = render_to_string("newsletter/emails/confirm_subject.txt", context).strip()
    text_body = render_to_string("newsletter/emails/confirm_body.txt", context)
    html_body = render_to_string("newsletter/emails/confirm_body.html", context)

    message = EmailMultiAlternatives(
        subject=subject,
        body=text_body,
        from_email=user_from_email(),
        to=[subscriber.email],
        connection=connection,
        headers={
            "X-Entity-Ref-ID": f"newsletter-doi:{subscriber.pk}",
        },
    )
    message.attach_alternative(html_body, "text/html")
    return message


def send_double_opt_in_email(subscriber: Subscriber, request) -> bool:
    token = subscriber.refresh_doi_token()
    message = build_double_opt_in_message(
        subscriber,
        confirmation_url=request.build_absolute_uri(reverse("newsletter:confirm", args=[token])),
        unsubscribe_url=build_unsubscribe_url(subscriber, request),
        connection=get_connection(timeout=10),
    )

    try:
        sent = message.send(fail_silently=False)
        return bool(sent)
    except (smtplib.SMTPException, TimeoutError, OSError) as exc:
        logger.exception(
            "Newsletter DOI email sending failed",
            extra={
                "subscriber_id": subscriber.pk,
                "email": subscriber.email,
                "path": request.path,
            },
        )
        raise NewsletterEmailTemporarilyUnavailable("smtp_send_failed") from exc
