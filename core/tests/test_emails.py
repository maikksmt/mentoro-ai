"""
E-mails to users, sent the way the site sends them: through the pages that
trigger them. Only the look and wording belong to this project; the tests also
pin what must not change with them - tokens, limits, silence about accounts.
"""
from __future__ import annotations

import logging
import re
import smtplib
import tempfile
from email import message_from_bytes, policy
from html.parser import HTMLParser
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from allauth.account.models import EmailAddress
from allauth.core.context import request_context
from allauth.socialaccount.models import SocialAccount, SocialApp, SocialLogin
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache
from django.core.management import CommandError, call_command
from django.test import RequestFactory, SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from django.utils.log import AdminEmailHandler
from django.utils.translation import override

from core.management.commands.preview_emails import NAMES, build
from newsletter.models import Subscriber

PASSWORD = "a-long-Passphrase-42"
SENDER = "noreply@example.com"


class Page(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.tags, self.links, self.lang, self.words = set(), [], None, []
        self.feed(html)
        self.text = " ".join(" ".join(self.words).split())

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        self.tags.add(tag)
        if tag == "a":
            self.links.append(attrs["href"])
        if tag == "html":
            self.lang = attrs["lang"]

    def handle_data(self, data):
        self.words.append(data)


@override_settings(DEFAULT_FROM_EMAIL=SENDER)
class EmailTestCase(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.user = get_user_model().objects.create_user("reader", "reader@example.com", PASSWORD)
        self.address = EmailAddress.objects.create(
            user=self.user, email=self.user.email, verified=True, primary=True
        )

    def speak(self, language):
        self.client.cookies[settings.LANGUAGE_COOKIE_NAME] = language

    def sent(self, *, to, language, subject):
        """The only message sent, checked for everything all of them share."""
        self.assertEqual([message.subject for message in mail.outbox], [subject])
        message = mail.outbox.pop()
        self.assertEqual(message.to, [to])
        self.assertEqual(message.from_email, f"MentoroAI <{SENDER}>")

        parsed = message_from_bytes(message.message().as_bytes(), policy=policy.default)
        self.assertEqual(parsed.get_content_type(), "multipart/alternative")
        plain, html = parsed.iter_parts()
        self.assertEqual((plain.get_content_type(), html.get_content_type()), ("text/plain", "text/html"))
        self.assertEqual({plain.get_content_charset(), html.get_content_charset()}, {"utf-8"})
        self.assertEqual(parsed["subject"], subject)
        text, page = plain.get_content(), Page(html.get_content())

        self.assertEqual(page.lang, language)
        self.assertFalse(page.tags & {"script", "img", "link", "iframe", "form"})
        greeting = {"de": ("Hallo,", "Viele Grüße"), "en": ("Hello,", "Kind regards")}[language]
        for word in (*greeting, "MentoroAI"):
            self.assertIn(word, text)
            self.assertIn(word, page.text)
        for link in page.links:
            self.assertRegex(link, r"^(https?://|mailto:)")
            # Whoever reads the text version gets to the same places.
            self.assertIn(link.removeprefix("mailto:"), text)
        self.assertIn(f"{settings.SITE_URL}/{language}/legal/privacy/", page.links)
        return text, page

    def action(self, text, page, part):
        """The link that contains ``part``: one address in both versions."""
        links = {link for link in page.links if part in link}
        self.assertEqual(len(links), 1)
        link = links.pop()
        self.assertTrue(link.startswith("http://testserver/"))
        self.assertIn(link, text)
        return link


class PasswordResetEmailTests(EmailTestCase):
    def request_reset(self, email, **extra):
        return self.client.post(reverse("account_reset_password"), {"email": email}, **extra)

    def test_link_leads_to_a_new_password_and_works_once(self):
        for language, subject in (
            ("de", "Setze dein MentoroAI-Passwort zurück"),
            ("en", "Reset your MentoroAI password"),
        ):
            with self.subTest(language):
                self.speak(language)
                self.request_reset(self.user.email)
                text, page = self.sent(to=self.user.email, language=language, subject=subject)
                self.assertIn({"de": "3 Tage gültig", "en": "valid for 3 days"}[language], text)
                link = self.action(text, page, "/password/reset/key/")

                form = self.client.get(link, follow=True)
                new = f"another-Passphrase-{language}"
                self.client.post(form.request["PATH_INFO"], {"password1": new, "password2": new})
                self.user.refresh_from_db()
                self.assertTrue(self.user.check_password(new))
                self.assertTrue(self.client.get(link).context["token_fail"])
                self.assertEqual(mail.outbox, [])

    def test_page_does_not_tell_whether_an_account_exists(self):
        known = self.request_reset(self.user.email)
        mail.outbox.clear()
        self.speak("de")
        unknown = self.request_reset("nobody@example.com")
        self.assertEqual((known.status_code, known.url), (unknown.status_code, unknown.url))
        text, page = self.sent(
            to="nobody@example.com", language="de", subject="Kein MentoroAI-Konto mit dieser E-Mail-Adresse"
        )
        # Registration is closed, so nobody is sent there.
        self.assertNotIn("signup", text + " ".join(page.links))

    @override_settings(ACCOUNT_SIGNUP_ENABLED=True)
    def test_unknown_address_is_invited_while_registration_is_open(self):
        self.speak("en")
        self.request_reset("nobody@example.com")
        text, page = self.sent(
            to="nobody@example.com", language="en", subject="No MentoroAI account with this email address"
        )
        self.action(text, page, "/accounts/signup/")

    @override_settings(ACCOUNT_RATE_LIMITS={"reset_password": "1/m/key"})
    def test_limit_stops_further_messages(self):
        self.request_reset(self.user.email)
        self.assertEqual(self.request_reset(self.user.email).status_code, 429)
        self.assertEqual(len(mail.outbox), 1)

    @override_settings(PASSWORD_RESET_TIMEOUT=12 * 3600)
    def test_named_lifetime_is_the_configured_one(self):
        self.speak("de")
        self.request_reset(self.user.email)
        self.assertIn("12 Stunden gültig", mail.outbox[0].body)

    def test_links_use_https_behind_the_proxy(self):
        with self.settings(SECURE_PROXY_SSL_HEADER=("HTTP_X_FORWARDED_PROTO", "https")):
            self.request_reset(self.user.email, HTTP_X_FORWARDED_PROTO="https", SERVER_PORT="443")
        self.assertIn("https://testserver/accounts/password/reset/key/", mail.outbox[0].body)
        self.assertNotIn("http://", mail.outbox[0].body)


CONFIRM = {"de": "Bestätige deine E-Mail-Adresse", "en": "Confirm your email address"}


class ConfirmationEmailTests(EmailTestCase):
    def test_new_address_is_confirmed_through_the_link(self):
        self.client.force_login(self.user)
        for language, subject in CONFIRM.items():
            with self.subTest(language):
                self.speak(language)
                new = f"o'brien+{language}@example.com"
                self.client.post(reverse("account_email"), {"action_add": "", "email": new})
                text, page = self.sent(to=new, language=language, subject=subject)
                self.assertIn(new, text)
                self.assertIn(new, page.text)
                link = self.action(text, page, "/confirm-email/")
                self.assertFalse(EmailAddress.objects.get(email=new).verified)
                self.client.post(link)
                self.assertTrue(EmailAddress.objects.get(email=new).verified)

    def test_repeated_request_sends_no_second_message(self):
        self.client.force_login(self.user)
        self.client.post(reverse("account_email"), {"action_add": "", "email": "new@example.com"})
        self.client.post(reverse("account_email"), {"action_send": "", "email": "new@example.com"})
        self.assertEqual(len(mail.outbox), 1)
        cache.clear()  # the waiting time is over
        self.client.post(reverse("account_email"), {"action_send": "", "email": "new@example.com"})
        self.assertEqual(len(mail.outbox), 2)

    def test_sign_in_with_an_unconfirmed_address(self):
        EmailAddress.objects.update(verified=False)
        self.speak("de")
        self.client.post(reverse("account_login"), {"login": self.user.email, "password": PASSWORD})
        self.assertNotIn("_auth_user_id", self.client.session)
        self.sent(to=self.user.email, language="de", subject=CONFIRM["de"])

    def sign_up(self, email):
        return self.client.post(
            reverse("account_signup"), {"email": email, "password1": PASSWORD, "password2": PASSWORD}
        )

    def test_registration_stays_closed(self):
        self.assertFalse(settings.ACCOUNT_SIGNUP_ENABLED)
        self.sign_up("new@example.com")
        self.assertEqual(mail.outbox, [])
        self.assertFalse(get_user_model().objects.filter(email="new@example.com").exists())

    @override_settings(ACCOUNT_SIGNUP_ENABLED=True)
    def test_registration_once_it_is_open(self):
        for language, welcome, taken in (
            ("de", "Willkommen bei MentoroAI", "Du hast bereits ein MentoroAI-Konto"),
            ("en", "Welcome to MentoroAI", "You already have a MentoroAI account"),
        ):
            with self.subTest(language):
                cache.clear()
                self.client.logout()
                self.speak(language)
                first = self.sign_up(f"{language}@example.com")
                text, page = self.sent(
                    to=f"{language}@example.com", language=language, subject=CONFIRM[language]
                )
                self.assertIn(welcome, text)
                self.assertIn(welcome, page.text)
                self.action(text, page, "/confirm-email/")

                self.client.logout()
                self.speak(language)
                again = self.sign_up(self.user.email)
                self.assertEqual((first.status_code, first.url), (again.status_code, again.url))
                text, page = self.sent(to=self.user.email, language=language, subject=taken)
                self.action(text, page, "/accounts/password/reset/")


class SecurityNoticeTests(EmailTestCase):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.user)

    def change_password(self, **extra):
        self.client.post(
            reverse("account_change_password"),
            {"oldpassword": PASSWORD, "password1": "new-Passphrase-77", "password2": "new-Passphrase-77"},
            **extra,
        )
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("new-Passphrase-77"))

    def create_social_app(self):
        SocialApp.objects.create(provider="github", name="GitHub", client_id="x").sites.add(settings.SITE_ID)

    def test_notices_are_not_switched_on(self):
        self.change_password()
        self.assertEqual(mail.outbox, [])

    @override_settings(ACCOUNT_EMAIL_NOTIFICATIONS=True)
    def test_browser_name_cannot_bring_html(self):
        self.speak("de")
        self.change_password(HTTP_USER_AGENT='<a href="https://evil.example">Ä & Ö</a>' + "x" * 120)
        self.assertNotIn("<a href=\"https://evil", mail.outbox[0].alternatives[0][0])
        text, page = self.sent(to=self.user.email, language="de", subject="Dein Passwort wurde geändert")
        self.assertIn('<a href="https://evil.example">Ä & Ö</a>xxx', text)
        self.assertIn("Ä & Ö", page.text)
        self.assertIn("127.0.0.1", text)

    @override_settings(ACCOUNT_EMAIL_NOTIFICATIONS=True)
    def test_every_notice_through_its_page(self):
        self.create_social_app()
        old = self.user.email
        for language, subjects in (
            ("de", ("Deine E-Mail-Adresse wurde geändert", "Eine E-Mail-Adresse wurde entfernt",
                    "Ein Anmeldedienst wurde getrennt", "Für dein Konto wurde ein Passwort festgelegt",
                    "Dein Passwort wurde zurückgesetzt")),
            ("en", ("Your email address was changed", "An email address was removed",
                    "A sign-in service was disconnected", "A password was set for your account",
                    "Your password was reset")),
        ):
            with self.subTest(language):
                cache.clear()
                self.user.refresh_from_db()
                self.client.force_login(self.user)
                self.speak(language)
                changed, removed, disconnected, password_set, password_reset = subjects
                new = f"second-{language}@example.com"
                EmailAddress.objects.create(user=self.user, email=new, verified=True)

                self.client.post(reverse("account_email"), {"action_primary": "", "email": new})
                text, page = self.sent(to=old, language=language, subject=changed)
                for address in (old, new):
                    self.assertIn(address, text)
                    self.assertIn(address, page.text)

                self.client.post(reverse("account_email"), {"action_remove": "", "email": old})
                text, _page = self.sent(to=new, language=language, subject=removed)
                self.assertIn(old, text)

                account = SocialAccount.objects.create(user=self.user, provider="github", uid=language)
                self.client.post(reverse("socialaccount_connections"), {"account": account.pk})
                text, page = self.sent(to=new, language=language, subject=disconnected)
                self.assertIn("GitHub", text)
                self.assertIn("GitHub", page.text)

                self.user.set_unusable_password()
                self.user.save()
                self.client.force_login(self.user)
                self.client.post(
                    reverse("account_set_password"), {"password1": PASSWORD, "password2": PASSWORD}
                )
                self.sent(to=new, language=language, subject=password_set)

                self.client.logout()
                self.speak(language)
                self.client.post(reverse("account_reset_password"), {"email": new})
                link = re.search(r"http://\S+/reset/key/\S+", mail.outbox.pop().body)[0]
                form = self.client.get(link, follow=True)
                self.client.post(form.request["PATH_INFO"], {"password1": PASSWORD, "password2": PASSWORD})
                self.sent(to=new, language=language, subject=password_reset)
                old = new


    @override_settings(ACCOUNT_EMAIL_NOTIFICATIONS=True)
    def test_connecting_a_service(self):
        """Entered where GitHub's answer has been checked; the way there needs GitHub."""
        self.create_social_app()
        for language, subject in (
            ("de", "Ein Anmeldedienst wurde verknüpft"),
            ("en", "A sign-in service was connected"),
        ):
            request = RequestFactory().get("/")
            request.user = self.user
            request.session = self.client.session
            login = SocialLogin(user=self.user, account=SocialAccount(provider="github", uid=language))
            with self.subTest(language), override(language), request_context(request):
                login.connect(request, self.user)
                text, page = self.sent(to=self.user.email, language=language, subject=subject)
                self.assertIn("GitHub", text)
                self.assertIn("GitHub", page.text)


class NewsletterEmailTests(EmailTestCase):
    def subscribe(self, language, email):
        with override(language):
            url = reverse("newsletter:subscribe")
        return self.client.post(url, {"email": email}, follow=True)

    def test_double_opt_in_and_unsubscribe_through_the_links(self):
        for language, subject in (
            ("de", "Bestätige deine Newsletter-Anmeldung"),
            ("en", "Confirm your newsletter subscription"),
        ):
            with self.subTest(language):
                email = f"o'brien-{language}@example.com"
                self.subscribe(language, email)
                text, page = self.sent(to=email, language=language, subject=subject)
                self.assertIn(email, text)
                self.assertIn(email, page.text)
                confirm = self.action(text, page, Subscriber.objects.get(email=email).doi_token)
                unsubscribe = next(link for link in page.links if "/u/" in link)

                self.assertFalse(Subscriber.objects.get(email=email).is_subscribed)
                self.assertEqual(self.client.get(confirm).status_code, 200)
                self.assertTrue(Subscriber.objects.get(email=email).is_subscribed)
                self.assertEqual(self.client.get(unsubscribe).status_code, 200)
                self.assertFalse(Subscriber.objects.get(email=email).is_subscribed)
                self.assertEqual(mail.outbox, [])

    def test_mail_server_failure_is_logged_and_explained(self):
        for error in (smtplib.SMTPServerDisconnected("gone"), TimeoutError(), ConnectionRefusedError()):
            with (
                self.subTest(type(error).__name__),
                patch("django.core.mail.backends.locmem.EmailBackend.send_messages", side_effect=error),
                self.assertLogs("newsletter.services", "ERROR"),
            ):
                cache.clear()
                page = self.subscribe("en", "later@example.com")
                self.assertContains(page, "try again later")
                self.assertFalse(Subscriber.objects.get(email="later@example.com").is_subscribed)

    def test_connection_gives_up_after_ten_seconds(self):
        with patch("newsletter.services.get_connection", wraps=mail.get_connection) as connect:
            self.subscribe("en", "someone@example.com")
        connect.assert_called_once_with(timeout=10)


class SenderTests(SimpleTestCase):
    def test_name_is_added_only_where_it_is_missing(self):
        for configured, expected in (
            ("noreply@example.com", "MentoroAI <noreply@example.com>"),
            ("MentoroAI Konto <noreply@example.com>", "MentoroAI Konto <noreply@example.com>"),
            (None, None),
        ):
            with self.subTest(configured), self.settings(DEFAULT_FROM_EMAIL=configured):
                self.assertEqual(build("newsletter_confirm").from_email or None, expected or settings.DEFAULT_FROM_EMAIL)
                self.assertEqual(build("password_reset_key").from_email or None, expected or settings.DEFAULT_FROM_EMAIL)


class TemplateTests(SimpleTestCase):
    def test_features_without_a_template_of_this_project_are_off(self):
        """The confirmation has a link, no code: see docs/EMAIL_SYSTEM.md before switching these on."""
        for name in ("EMAIL_VERIFICATION_BY_CODE_ENABLED", "PASSWORD_RESET_BY_CODE_ENABLED", "LOGIN_BY_CODE_ENABLED"):
            self.assertFalse(getattr(settings, f"ACCOUNT_{name}", False))

    def test_every_email_can_be_previewed(self):
        folder = Path(settings.BASE_DIR) / "templates"
        found = {path.name.removesuffix("_subject.txt") for path in folder.rglob("email*/*_subject.txt")}
        self.assertEqual(found - {"confirm"} | {"newsletter_confirm"}, set(NAMES))

    def test_text_and_html_say_the_same(self):
        for language in ("de", "en"):
            for name in NAMES:
                with self.subTest(name, language=language), override(language):
                    message = build(name)
                    page = Page(message.alternatives[0][0])
                    content = " ".join([page.text, *page.links])
                    for line in filter(None, map(str.strip, message.body.splitlines())):
                        for part in re.split(r": (?=\S)|:$", line):
                            if part not in {"---", ""} and "http" not in part:
                                self.assertIn(part, content)


class PreviewCommandTests(SimpleTestCase):
    def test_writes_all_files_and_sends_nothing(self):
        with tempfile.TemporaryDirectory() as folder:
            call_command("preview_emails", output=Path(folder), stdout=StringIO())
            files = {str(path.relative_to(folder)) for path in Path(folder).rglob("*.*")}
        self.assertEqual(
            files,
            {f"{code}/{name}.{kind}" for code in ("de", "en") for name in NAMES for kind in ("html", "txt", "eml")}
            | {"index.html"},
        )
        self.assertEqual(getattr(mail, "outbox", []), [])

    def test_refuses_folders_the_web_server_delivers_and_unknown_names(self):
        with self.assertRaises(CommandError):
            call_command("preview_emails", output=Path(settings.MEDIA_ROOT) / "mails")
        with self.assertRaises(CommandError):
            call_command("preview_emails", "nothing")


@override_settings(ADMINS=[("Admin", "admin@example.com")], SERVER_EMAIL="server@example.com")
class AdminReportTests(TestCase):
    """Django's own error reports, as mentoroai/settings/production.py configures them."""

    def test_report_names_site_and_cause_and_hides_secrets(self):
        handler = AdminEmailHandler(include_html=True)
        handler.setLevel(logging.ERROR)
        logger = logging.getLogger("django.request")
        logger.addHandler(handler)
        self.addCleanup(logger.removeHandler, handler)
        self.client.raise_request_exception = False
        self.client.force_login(get_user_model().objects.create_user("reader"))
        session = self.client.cookies[settings.SESSION_COOKIE_NAME].value

        with patch("content.views.home.HomePageView.get", side_effect=ValueError("the cause")):
            response = self.client.get("/en/", HTTP_AUTHORIZATION="Bearer do-not-show")

        self.assertEqual(response.status_code, 500)
        self.assertEqual(len(mail.outbox), 1)
        report = mail.outbox[0]
        self.assertTrue(report.subject.startswith("[MentoroAI] ERROR"))
        self.assertIn("/en/", report.subject)
        self.assertEqual((report.to, report.from_email), (["admin@example.com"], "server@example.com"))
        html = report.alternatives[0][0]
        for content in (report.body, html):
            self.assertIn("ValueError", content)
            self.assertIn("the cause", content)
            self.assertIn("Traceback", content)
            for secret in (session, "do-not-show", settings.SECRET_KEY):
                self.assertNotIn(secret, content)
