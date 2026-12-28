from allauth.account import app_settings as account_settings
from django import template
from django.conf import settings
from django.urls import reverse
from django.utils import timezone
from django.utils.formats import date_format
from django.utils.translation import ngettext

from core.emails import CONTACT_EMAIL
from core.seo.utils import absolute_url

register = template.Library()


@register.simple_tag
def site_link(url_name):
    """Absolute address of a page in the active language, based on SITE_URL."""
    return absolute_url(reverse(url_name))


@register.simple_tag
def contact_email():
    return CONTACT_EMAIL


@register.simple_tag
def link_lifetime(kind):
    """How long a link is valid, as configured: "3 days", "12 hours"."""
    seconds = {
        "password_reset": settings.PASSWORD_RESET_TIMEOUT,
        "email_confirmation": account_settings.EMAIL_CONFIRMATION_EXPIRE_DAYS * 86400,
    }[kind]
    days, hours = seconds // 86400, max(1, seconds // 3600)
    if days:
        return ngettext("%(count)d day", "%(count)d days", days) % {"count": days}
    return ngettext("%(count)d hour", "%(count)d hours", hours) % {"count": hours}


@register.simple_tag
def moment(value):
    """Date and time with the time zone: a reader may live in another one."""
    local = timezone.localtime(value)
    return f"{date_format(local, 'DATETIME_FORMAT')} ({local.tzname()})"
