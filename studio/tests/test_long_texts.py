"""What the editor's script needs to fold long texts and to keep a reference
open. The behaviour itself is covered by the browser tests in ``e2e/``."""
from __future__ import annotations

from django.test import TestCase
from lxml import html

from studio.tests.helpers import make_content, make_people, signed_in, url_for


class LongTextMarkupTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        make_people(cls)

    def page(self, obj, language="en"):
        response = signed_in(self.author).get(url_for("content_edit", obj) + f"?content={language}")
        self.assertEqual(response.status_code, 200)
        return html.fromstring(response.content.decode())

    def test_every_row_can_be_folded_and_starts_open(self):
        """Without JavaScript nothing may be hidden, so the server never folds."""
        for key, count in (("guides", 2), ("comparisons", 2)):
            with self.subTest(key=key):
                page = self.page(make_content(key, self.author))
                toggles = page.xpath("//button[@data-toggle-row][not(ancestor::template)]")
                self.assertEqual(len(toggles), count)
                for toggle in toggles:
                    self.assertEqual((toggle.get("type"), toggle.get("aria-expanded")), ("button", "true"))
                    self.assertRegex(" ".join(toggle.text_content().split()), r"^\d\. \S")
                self.assertFalse(page.xpath("//*[contains(@class, 'is-folded')]"))

    def test_the_button_for_all_rows_names_an_existing_list(self):
        for key in ("guides", "comparisons"):
            with self.subTest(key=key):
                page = self.page(make_content(key, self.author))
                (button,) = page.xpath("//button[@data-toggle-all]")
                self.assertTrue(page.xpath(f"//*[@data-rows='{button.get('data-toggle-all')}']"))
                self.assertTrue(button.get("data-text-open") and button.get("data-text-close"))

    def test_the_reference_is_a_named_region_in_its_own_language(self):
        page = self.page(make_content("guides", self.author, languages=("en", "de")), "de")
        (reference,) = page.xpath("//details[@data-remember='reference']")
        (body,) = reference.xpath("./div")
        self.assertEqual((body.get("lang"), body.get("role"), body.get("tabindex")), ("en", "region", "0"))
        self.assertTrue(body.get("aria-label"))
