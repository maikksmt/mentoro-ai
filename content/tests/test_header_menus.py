"""The header's account menu and language switch, as different people get them."""
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import translation
from lxml import html

from studio.tests.helpers import make_user


def _header(client, address="/de/guides/"):
    return html.fromstring(client.get(address).content.decode()).xpath("//header")[0]


class AccountMenuTests(TestCase):
    def setUp(self):
        translation.activate("de")

    def _menu(self, user):
        self.client.force_login(user)
        header = _header(self.client)
        return header, header.xpath('.//div[@id="user-menu"]')[0]

    def test_visitors_get_a_link_to_sign_in_and_no_menu(self):
        header = _header(self.client)
        self.assertEqual(header.xpath('.//*[@id="user-menu"]'), [])
        self.assertEqual(len(header.xpath(f'.//a[@href="{reverse("account_login")}"]')), 1)

    def test_readers_get_their_account_and_nothing_of_the_studio(self):
        user = get_user_model().objects.create_user("reader", "reader@example.test", "pw")
        header, menu = self._menu(user)
        self.assertEqual(menu.xpath(".//a/@href"), [reverse("account_dashboard")])
        self.assertEqual(menu.xpath(".//form/@action"), [reverse("account_logout")])
        self.assertIn("reader@example.test", menu.text_content())
        self.assertEqual(header.xpath('.//*[contains(@class, "nav-studio")]'), [])

    def test_authors_reach_the_studio_from_both_navigations(self):
        header, menu = self._menu(make_user("author", "Author"))
        self.assertEqual(menu.xpath(".//a/@href"), [reverse("account_dashboard"), reverse("studio:content")])
        self.assertEqual(
            header.xpath('.//*[contains(@class, "nav-studio")]/a/@href'), [reverse("studio:dashboard")] * 2
        )

    def test_administration_is_offered_to_superusers(self):
        _, menu = self._menu(get_user_model().objects.create_superuser("root", "root@example.test", "pw"))
        self.assertIn(reverse("admin:index"), menu.xpath(".//a/@href"))

    def test_signing_out_needs_no_second_page(self):
        self._menu(get_user_model().objects.create_user("reader", "reader@example.test", "pw"))
        self.client.post(reverse("account_logout"))
        self.assertNotIn("_auth_user_id", self.client.session)


class LanguageMenuTests(TestCase):
    def test_each_language_names_itself_and_the_current_one_is_marked(self):
        entries = _header(self.client).xpath('.//div[@id="language-menu"]//button')
        self.assertEqual(
            {entry.get("lang"): (entry.text_content().strip(), entry.get("aria-current")) for entry in entries},
            {"de": ("Deutsch", "true"), "en": ("English", None)},
        )

    def test_pages_without_a_language_in_their_address_switch_too(self):
        address = reverse("account_login")
        response = self.client.post(reverse("set_language"), {"language": "en", "next": address}, follow=True)
        self.assertEqual(response.redirect_chain[-1][0], address)
        self.assertEqual(_header(self.client, address).getparent().getparent().get("lang"), "en")
