# accounts/adapters.py
import logging

from allauth.account.adapter import DefaultAccountAdapter
from django.conf import settings
from django.core.exceptions import PermissionDenied

from core.emails import user_from_email

logger = logging.getLogger(__name__)


class ToggleSignupAccountAdapter(DefaultAccountAdapter):
    def is_open_for_signup(self, request):
        return getattr(settings, "ACCOUNT_SIGNUP_ENABLED", True)

    def get_from_email(self):
        return user_from_email()

    def get_client_ip(self, request):
        """
        Without X-Forwarded-For and with a Unix socket between nginx and the
        application no address is known, and allauth would refuse every login.
        Everybody then shares one rate limit instead, as before allauth 65.14.2.
        That still slows down guessing, but one client can use up the limit for all.
        """
        try:
            return super().get_client_ip(request)
        except PermissionDenied:
            logger.warning("Client address unknown: check X-Forwarded-For in the proxy configuration.")
            return "127.0.0.1"
