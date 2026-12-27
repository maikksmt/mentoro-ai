"""The interface language of the Studio is switched on every page, and the
language of the content stays what it was."""
from __future__ import annotations

from django.test import TestCase
from django.utils import translation
from lxml import html

from studio.tests.helpers import make_content, make_people, signed_in, url_for


class LanguageSwitchTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        make_people(cls)

    def setUp(self):
        self.addCleanup(translation.activate, translation.get_language())
        self.client = signed_in(self.author)

    def switch(self, address, language):
        """Presses the button on the page at `address`, as a browser would."""
        page = html.fromstring(self.client.get(address).content.decode())
        form = page.xpath("//form[contains(@action, 'setlang')]")[0]
        self.assertTrue(form.xpath(f".//button[@name='language'][@value='{language}']"))
        return self.client.post(
            form.get("action"),
            {"next": form.xpath(".//input[@name='next']/@value")[0], "language": language},
            follow=True,
        )

    def shown(self, response):
        page = html.fromstring(response.content.decode())
        return page.get("lang"), page.xpath("//form[contains(@action, 'setlang')]//*[@aria-current]/@value")

    def test_a_page_is_shown_again_in_the_other_language(self):
        for source, target in (("de", "en"), ("en", "de")):
            for path in ("", "content/?scope=mine&q=KI%20%26%20Co", "media/", "help/"):
                with self.subTest(target=target, path=path):
                    response = self.switch(f"/{source}/studio/{path}", target)
                    self.assertEqual(response.redirect_chain, [(f"/{target}/studio/{path}", 302)])
                    self.assertEqual(response.status_code, 200)
                    self.assertEqual(self.shown(response), (target, [target]))

    def test_the_language_of_the_content_stays(self):
        with translation.override("de"):
            address = url_for("content_edit", make_content("guides", self.author)) + "?content=en"
        response = self.switch(address, "en")
        self.assertEqual(self.shown(response), ("en", ["en"]))
        self.assertEqual(
            response.redirect_chain[-1][0], address.replace("/de/", "/en/", 1)
        )
        self.assertTrue(response.redirect_chain[-1][0].endswith("?content=en"))

    def test_pressing_the_current_language_changes_nothing(self):
        response = self.switch("/de/studio/help/", "de")
        self.assertEqual(response.redirect_chain, [("/de/studio/help/", 302)])
