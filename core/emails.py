"""What all e-mails to users have in common. See docs/EMAIL_SYSTEM.md."""
from __future__ import annotations

from email.utils import formataddr, parseaddr

from django.conf import settings

#: The address named in the legal notice.
CONTACT_EMAIL = "contact@mentoro-ai.com"


def user_from_email() -> str | None:
    """
    DEFAULT_FROM_EMAIL with "MentoroAI" as the sender's name, unless the setting
    brings a name itself. The address is never changed.
    """
    configured = settings.DEFAULT_FROM_EMAIL
    name, address = parseaddr(configured or "")
    if name or not address:
        return configured
    return formataddr((settings.SITE_NAME, address))
