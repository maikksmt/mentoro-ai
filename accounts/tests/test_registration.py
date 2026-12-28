"""Who gets an account, how many of them, and what a new account may do (nothing)."""
from allauth.account.models import EmailAddress
from allauth.core.context import request_context
from allauth.core.exceptions import ImmediateHttpResponse
from allauth.socialaccount.helpers import complete_social_login
from allauth.socialaccount.models import SocialAccount, SocialApp
from allauth.socialaccount.providers.base import AuthProcess
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.contrib.messages.storage.fallback import FallbackStorage
from django.core import mail
from django.core.cache import cache
from django.test import RequestFactory, TestCase, override_settings
from django.urls import reverse

from core.authz import EditorialActor

User = get_user_model()
PASSWORD = "a-long-Passphrase-42"


def limits(**changed):
    return override_settings(ACCOUNT_RATE_LIMITS={**settings.ACCOUNT_RATE_LIMITS, **changed})


@override_settings(ACCOUNT_SIGNUP_ENABLED=True, DEFAULT_FROM_EMAIL="noreply@example.com")
class RegistrationTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        for provider in ("google", "github"):
            SocialApp.objects.create(provider=provider, name=provider, client_id="x").sites.add(settings.SITE_ID)

    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)

    def sign_up(self, email, *, address="192.0.2.1", **extra):
        self.client.logout()
        return self.client.post(
            reverse("account_signup"),
            {"email": email, "password1": PASSWORD, "password2": PASSWORD, **extra},
            REMOTE_ADDR=address,
        )

    def through(self, provider, answer, *, address="192.0.2.1", user=None, process=AuthProcess.LOGIN):
        """Entered where the service's answer has been checked; the way there needs the service."""
        request = RequestFactory().get("/", REMOTE_ADDR=address)
        request.user = user or AnonymousUser()
        request.session = self.client.session
        request._messages = FallbackStorage(request)
        with request_context(request):
            login = SocialApp.objects.get(provider=provider).get_provider(request).sociallogin_from_response(
                request, answer
            )
            login.state = {"process": process}
            try:
                return complete_social_login(request, login)
            except ImmediateHttpResponse as refused:  # the middleware answers with it
                return refused.response

    def google(self, name, **kwargs):
        return self.through(
            "google", {"sub": name, "email": f"{name}@example.com", "email_verified": True}, **kwargs
        )

    def github(self, name, *, verified, **kwargs):
        email = {"email": f"{name}@example.com", "primary": True, "verified": verified}
        return self.through("github", {"id": name, "login": name, "emails": [email]}, **kwargs)


class NewAccountTests(RegistrationTestCase):
    def test_new_accounts_have_no_rights(self):
        self.sign_up("form@example.com")
        self.google("google")
        self.github("github", verified=True)
        self.assertEqual(User.objects.count(), 3)
        for user in User.objects.all():
            with self.subTest(user.email):
                self.assertFalse(user.is_staff or user.is_superuser)
                self.assertFalse(user.groups.exists())
                self.assertEqual(user.get_all_permissions(), set())
                self.assertFalse(EditorialActor(user).has_studio_access)
                self.client.force_login(user)
                self.assertEqual(self.client.get(reverse("studio:dashboard")).status_code, 403)
                self.assertEqual(self.client.get(reverse("admin:index")).status_code, 302)

    def test_extra_form_fields_bring_no_rights(self):
        self.sign_up("sly@example.com", is_staff="on", is_superuser="on", groups="1")
        user = User.objects.get(email="sly@example.com")
        self.client.force_login(user)
        self.client.post(
            reverse("account_dashboard"),
            {"first_name": "S", "last_name": "L", "is_staff": "on", "is_superuser": "on", "groups": "1"},
        )
        user.refresh_from_db()
        self.assertEqual(user.first_name, "S")
        self.assertFalse(user.is_staff or user.is_superuser or user.groups.exists())

    def test_address_github_has_not_confirmed_has_to_be_confirmed_here(self):
        self.github("stranger", verified=False)
        self.assertFalse(EmailAddress.objects.get(email="stranger@example.com").verified)
        self.assertEqual([message.to for message in mail.outbox], [["stranger@example.com"]])

    def test_address_confirmed_by_the_service_needs_no_message(self):
        self.google("reader")
        self.github("coder", verified=True)
        self.assertEqual(EmailAddress.objects.filter(verified=True).count(), 2)
        self.assertEqual(mail.outbox, [])

    @override_settings(ACCOUNT_SIGNUP_ENABLED=False)
    def test_closed_means_closed_for_every_way(self):
        self.sign_up("form@example.com")
        self.google("google")
        self.github("github", verified=True)
        self.assertFalse(User.objects.exists())


class BotTests(RegistrationTestCase):
    def test_filled_trap_creates_nothing_and_looks_like_success(self):
        honest = self.sign_up("reader@example.com")
        mail.outbox.clear()
        bot = self.sign_up("bot@example.com", website="https://spam.example")
        self.assertEqual((bot.status_code, bot.url), (honest.status_code, honest.url))
        self.assertFalse(User.objects.filter(email="bot@example.com").exists())
        self.assertEqual(mail.outbox, [])

    def test_trap_is_hidden_from_everybody_else(self):
        page = self.client.get(reverse("account_signup"))
        self.assertContains(page, '<div class="sr-only" aria-hidden="true">', count=1)
        self.assertContains(page, 'name="website"', count=1)

    @limits(signup="2/h/ip")
    def test_form_and_services_share_one_limit_per_address(self):
        self.sign_up("one@example.com")
        self.google("two")
        with self.assertLogs("accounts.adapters", "WARNING"):
            self.assertEqual(self.google("three").status_code, 429)
        self.assertEqual(self.sign_up("four@example.com").status_code, 429)
        self.assertEqual(User.objects.count(), 2)
        self.google("five", address="192.0.2.2")
        self.assertEqual(User.objects.count(), 3)

    @limits(signup_total="2/d/key")
    def test_many_addresses_together_reach_the_total_limit(self):
        self.sign_up("one@example.com", address="192.0.2.1")
        self.google("two", address="192.0.2.2")
        with self.assertLogs("accounts.adapters", "WARNING"):
            self.assertEqual(self.google("three", address="192.0.2.3").status_code, 429)
            refused = self.sign_up("four@example.com", address="192.0.2.4")
        self.assertEqual(refused.status_code, 429)
        self.assertTemplateUsed(refused, "429.html")
        self.assertEqual(User.objects.count(), 2)

    @limits(signup="1/h/ip", signup_total="1/d/key")
    def test_limits_do_not_lock_out_people_who_have_an_account(self):
        self.google("reader")
        user = User.objects.get()
        for _ in range(3):
            self.assertEqual(self.google("reader").status_code, 302)
        self.github("reader-on-github", verified=True, user=user, process=AuthProcess.CONNECT)
        self.assertEqual(SocialAccount.objects.filter(user=user).count(), 2)
