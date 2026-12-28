from django.test import TestCase
from django.urls import reverse
from django.utils import translation


class CookiePolicyThemeSectionTests(TestCase):
    """Beta 8.4: the cookie policy must describe the theme choice as a
    localStorage entry, not as a cookie (Beta 8.3 moved it out of cookies)."""

    def _get_html(self):
        with translation.override("en"):
            resp = self.client.get(reverse("legal:cookies"))
        self.assertEqual(resp.status_code, 200)
        return resp.content.decode()

    def test_mentions_local_storage(self):
        self.assertIn("localStorage", self._get_html())

    def test_mentions_storage_key(self):
        self.assertIn("mentoroai-theme", self._get_html())

    def test_no_longer_mentions_old_theme_cookie(self):
        self.assertNotIn("preferred_theme", self._get_html())

    def test_theme_is_not_described_as_a_cookie(self):
        self.assertIn("rather than a cookie", self._get_html())

    def test_no_fixed_expiry_claimed_for_theme_entry(self):
        html = self._get_html()
        # Analytics cookies document a lifetime ("expires after ..."); the
        # theme entry must not carry the same kind of claim.
        theme_section = html.split("Local theme preference", 1)[1].split("Statistics cookies", 1)[0]
        self.assertNotIn("expires", theme_section)

    def test_other_main_sections_still_present(self):
        html = self._get_html()
        self.assertIn("Technically necessary cookies", html)
        self.assertIn("Statistics cookies (Google Analytics 4)", html)
        self.assertIn("Cookie control", html)


class PrivacyPolicyThemeSectionTests(TestCase):
    """Beta 8.4: the privacy policy must not describe the theme choice as a
    server-transmitted cookie."""

    def _get_html(self):
        with translation.override("en"):
            resp = self.client.get(reverse("legal:privacy"))
        self.assertEqual(resp.status_code, 200)
        return resp.content.decode()

    def test_mentions_local_storage(self):
        self.assertIn("localStorage", self._get_html())

    def test_mentions_storage_key(self):
        self.assertIn("mentoroai-theme", self._get_html())

    def test_no_longer_mentions_old_theme_cookie(self):
        self.assertNotIn("preferred_theme", self._get_html())

    def test_does_not_claim_theme_is_transmitted(self):
        self.assertIn("not transmitted to us", self._get_html())

    def test_other_main_sections_still_present(self):
        html = self._get_html()
        self.assertIn("Cookies, tracking and consent management", html)
        self.assertIn("Consent management (Klaro)", html)
        self.assertIn("Google Tag Manager", html)


class GermanLegalWordingTests(TestCase):
    """The German legal pages address readers as "Sie" throughout."""

    def _main_html(self, name):
        with translation.override("de"):
            resp = self.client.get(reverse(name))
        self.assertEqual(resp.status_code, 200)
        # Navigation and footer say "du", like the rest of the site.
        return resp.content.decode().split('<section class="prose', 1)[1].split("</section>", 1)[0]

    def test_formal_address_only(self):
        for name in ("legal:privacy", "legal:cookies"):
            with self.subTest(page=name):
                self.assertNotRegex(self._main_html(name), r"\b([Dd]u|[Dd]ich|[Dd]ir|[Dd]ein(e[mnrs]?)?)\b")

    def test_consent_cookie_has_the_configured_name(self):
        for name in ("legal:privacy", "legal:cookies"):
            with self.subTest(page=name):
                html = self._main_html(name)
                self.assertIn("klaro", html)
                self.assertNotIn("CookieConsent", html)

    def test_technical_terms_are_not_garbled(self):
        self.assertIn("Cross-Site-Request-Forgery", self._main_html("legal:cookies"))
        self.assertIn("<h2>„Do Not Track“-Signale</h2>", self._main_html("legal:privacy"))
