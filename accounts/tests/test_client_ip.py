"""Whose login attempts are counted together (allauth's rate limits)."""
from django.test import RequestFactory, SimpleTestCase, override_settings

from accounts.adapters import ToggleSignupAccountAdapter
from newsletter.security import get_client_ip


class ClientAddressTests(SimpleTestCase):
    def address(self, **meta):
        request = RequestFactory().get("/", **meta)
        return ToggleSignupAccountAdapter(request).get_client_ip(request)

    @override_settings(ALLAUTH_TRUSTED_PROXY_COUNT=1)
    def test_behind_nginx_the_address_nginx_saw_counts(self):
        self.assertEqual(
            self.address(REMOTE_ADDR="127.0.0.1", HTTP_X_FORWARDED_FOR="203.0.113.9, 198.51.100.7"), "198.51.100.7"
        )

    def test_without_a_named_proxy_the_header_is_not_believed(self):
        self.assertEqual(self.address(REMOTE_ADDR="192.0.2.4", HTTP_X_FORWARDED_FOR="203.0.113.9"), "192.0.2.4")

    @override_settings(ALLAUTH_TRUSTED_PROXY_COUNT=1)
    def test_unknown_address_shares_one_limit_instead_of_refusing_everybody(self):
        with self.assertLogs("accounts.adapters", "WARNING"):
            self.assertEqual(self.address(REMOTE_ADDR=""), "127.0.0.1")

    @override_settings(ALLAUTH_TRUSTED_PROXY_COUNT=1)
    def test_newsletter_does_not_believe_an_address_the_client_made_up(self):
        request = RequestFactory().get("/", REMOTE_ADDR="127.0.0.1", HTTP_X_FORWARDED_FOR="203.0.113.9, 198.51.100.7")
        self.assertEqual(get_client_ip(request), "198.51.100.7")
