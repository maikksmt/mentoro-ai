# accounts/adapters.py
import logging

from allauth.account.adapter import DefaultAccountAdapter
from allauth.core.exceptions import ImmediateHttpResponse
from allauth.core.internal import ratelimit
from allauth.socialaccount.adapter import DefaultSocialAccountAdapter
from allauth.socialaccount.providers.base import AuthProcess
from django.conf import settings
from django.core.exceptions import PermissionDenied

from core.emails import user_from_email

logger = logging.getLogger(__name__)


def enforce_limit(request, action, key=None):
    """
    Counts against ``ACCOUNT_RATE_LIMITS[action]`` and answers 429 beyond it.
    allauth's public function ignores GET, but Google and GitHub send people
    back with GET.
    """
    if not ratelimit.consume(request, app="allauth.account", action=action, key=key, limit_get=True):
        logger.warning("Registration refused: limit %s reached.", action)
        raise ImmediateHttpResponse(ratelimit.respond_429(request))


def enforce_total_limit(request):
    """Bots with many addresses pass every limit per address, but not this one."""
    enforce_limit(request, "signup_total", key="all")


class ToggleSignupAccountAdapter(DefaultAccountAdapter):
    def is_open_for_signup(self, request):
        return getattr(settings, "ACCOUNT_SIGNUP_ENABLED", False)

    def save_user(self, request, user, form, commit=True):
        enforce_total_limit(request)
        return super().save_user(request, user, form, commit=commit)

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


class LimitedSocialAccountAdapter(DefaultSocialAccountAdapter):
    """allauth limits its registration form, but not registration through a service."""

    def pre_social_login(self, request, sociallogin):
        registers = not sociallogin.is_existing and sociallogin.state.get("process") != AuthProcess.CONNECT
        if registers and self.is_open_for_signup(request, sociallogin):
            enforce_limit(request, "signup")

    def save_user(self, request, sociallogin, form=None):
        if form is None:  # with a form, the account adapter counts
            enforce_total_limit(request)
        return super().save_user(request, sociallogin, form)
